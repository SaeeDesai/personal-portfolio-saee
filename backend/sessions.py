from datetime import datetime, timedelta, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import distinct, func, select
from sqlalchemy.orm import Session

from backend.auth import require_admin
from backend.database import get_db
from backend.models import AnalyticsEvent, Campaign
from backend.session_schemas import (
    AttributionFilter,
    SessionActivityEvent,
    SessionCampaign,
    SessionListResponse,
    SessionSummary,
    SessionTimelineResponse,
)


router = APIRouter(
    prefix="/analytics/sessions",
    tags=["Session Activity"],
    dependencies=[Depends(require_admin)],
)

events = AnalyticsEvent


def resolve_window(days, as_of):
    now = datetime.now(timezone.utc)

    if as_of is None:
        as_of = now

    if as_of.tzinfo is None or as_of.utcoffset() is None:
        raise HTTPException(
            status_code=422,
            detail="as_of must include a timezone",
        )

    as_of = as_of.astimezone(timezone.utc)

    if as_of > now:
        raise HTTPException(
            status_code=422,
            detail="as_of cannot be in the future",
        )

    return as_of - timedelta(days=days), as_of


def window_conditions(since, as_of):
    return (
        events.created_at >= since,
        events.created_at <= as_of,
    )


def count_event(event_type):
    return func.count(events.id).filter(
        events.event_type == event_type
    )


def session_summary_query(since, as_of):
    return (
        select(
            events.session_id.label("session_id"),

            func.min(events.created_at).label(
                "first_recorded_at"
            ),

            func.max(events.created_at).label(
                "last_recorded_at"
            ),

            func.count(events.id).label("event_count"),

            func.count(events.id).filter(
                events.event_type.not_in(
                    ("active_duration", "scroll_depth")
                )
            ).label("timeline_event_count"),

            count_event("scroll_depth").label(
                "scroll_event_count"
            ),

            count_event("active_duration").label(
                "duration_event_count"
            ),

            count_event("page_view").label("page_views"),
            count_event("resume_click").label("resume_clicks"),
            count_event("project_click").label("project_clicks"),

            count_event("publication_click").label(
                "publication_clicks"
            ),

            count_event("contact_click").label("contact_clicks"),
            count_event("github_click").label("github_clicks"),

            func.coalesce(
                func.sum(events.active_seconds).filter(
                    events.event_type == "active_duration"
                ),
                0,
            ).label("active_seconds"),

            func.max(events.scroll_depth).filter(
                events.event_type == "scroll_depth"
            ).label("max_scroll_depth"),

            func.array_agg(
                distinct(
                    func.coalesce(
                        events.device_type,
                        "unknown",
                    )
                )
            ).label("device_types"),

            func.array_agg(
                distinct(
                    func.coalesce(
                        events.referrer_domain,
                        "direct_or_unknown",
                    )
                )
            ).filter(
                events.event_type == "page_view"
            ).label("referral_sources"),

            func.count(
                distinct(events.campaign_id)
            ).label("campaign_count"),

            func.count(events.id).filter(
                events.campaign_id.is_(None)
            ).label("unattributed_event_count"),
        )
        .where(*window_conditions(since, as_of))
        .group_by(events.session_id)
    )


def load_summary_campaigns(
    db, session_ids, since, as_of
):
    """Load bounded campaign metadata for the selected page.

    Attribution includes all recorded event types, including
    scroll and duration reports that are summarized separately.
    """

    if not session_ids:
        return {}

    associations = (
        select(
            events.session_id.label("session_id"),
            Campaign.id.label("campaign_id"),
            Campaign.company,
            Campaign.role,
        )
        .join(
            Campaign,
            events.campaign_id == Campaign.id,
        )
        .where(
            events.session_id.in_(session_ids),
            *window_conditions(since, as_of),
        )
        .distinct()
        .subquery()
    )

    ranked = (
        select(
            associations,
            func.row_number().over(
                partition_by=associations.c.session_id,
                order_by=(
                    associations.c.company,
                    associations.c.role,
                    associations.c.campaign_id,
                ),
            ).label("position"),
        )
        .subquery()
    )

    rows = db.execute(
        select(ranked)
        .where(ranked.c.position <= 100)
        .order_by(
            ranked.c.session_id,
            ranked.c.position,
        )
    ).all()

    result = {}

    for row in rows:
        result.setdefault(
            row.session_id, []
        ).append(
            SessionCampaign(
                campaign_id=row.campaign_id,
                company=row.company,
                role=row.role,
            )
        )

    return result


def build_summary(row, campaigns):
    has_unattributed = row.unattributed_event_count > 0

    if row.campaign_count == 0:
        attribution = "unattributed"

    elif row.campaign_count == 1 and not has_unattributed:
        attribution = "single_campaign"

    else:
        attribution = "mixed"

    return SessionSummary(
        session_id=row.session_id,

        first_recorded_at=row.first_recorded_at,
        last_recorded_at=row.last_recorded_at,

        event_count=row.event_count,
        timeline_event_count=row.timeline_event_count,
        scroll_event_count=row.scroll_event_count,
        duration_event_count=row.duration_event_count,

        recorded_span_seconds=(
            row.last_recorded_at
            - row.first_recorded_at
        ).total_seconds(),

        page_views=row.page_views,
        resume_clicks=row.resume_clicks,
        project_clicks=row.project_clicks,
        publication_clicks=row.publication_clicks,
        contact_clicks=row.contact_clicks,
        github_clicks=row.github_clicks,

        active_seconds=row.active_seconds,
        max_scroll_depth=row.max_scroll_depth,

        device_types=sorted(row.device_types or []),

        referral_sources=sorted(
            row.referral_sources or []
        ),

        attribution=attribution,
        campaign_count=row.campaign_count,
        has_unattributed_activity=has_unattributed,
        campaigns=campaigns,
    )


@router.get(
    "",
    response_model=SessionListResponse,
)
def list_sessions(
    days: int = Query(default=7, ge=1, le=90),
    as_of: datetime | None = None,
    attribution: AttributionFilter = "all",
    limit: int = Query(default=20, ge=1, le=50),
    offset: int = Query(default=0, ge=0, le=10000),
    db: Session = Depends(get_db),
):
    since, as_of = resolve_window(days, as_of)

    summaries = session_summary_query(
        since, as_of
    ).subquery()

    query = select(summaries)

    if attribution == "single_campaign":
        query = query.where(
            summaries.c.campaign_count == 1,
            summaries.c.unattributed_event_count == 0,
        )

    elif attribution == "mixed":
        query = query.where(
            (summaries.c.campaign_count > 1)
            | (
                (summaries.c.campaign_count == 1)
                & (
                    summaries.c.unattributed_event_count > 0
                )
            )
        )

    elif attribution == "unattributed":
        query = query.where(
            summaries.c.campaign_count == 0
        )

    query = (
        query.order_by(
            summaries.c.last_recorded_at.desc(),
            summaries.c.session_id.desc(),
        )
        .limit(limit + 1)
        .offset(offset)
    )

    rows = db.execute(query).all()

    selected = rows[:limit]

    campaign_map = load_summary_campaigns(
        db,
        [row.session_id for row in selected],
        since,
        as_of,
    )

    return SessionListResponse(
        days=days,
        since=since,
        as_of=as_of,
        limit=limit,
        offset=offset,
        has_more=len(rows) > limit,
        sessions=[
            build_summary(
                row,
                campaign_map.get(row.session_id, []),
            )
            for row in selected
        ],
    )


@router.get(
    "/{session_id}",
    response_model=SessionTimelineResponse,
)
def get_session_timeline(
    session_id: UUID,
    days: int = Query(default=7, ge=1, le=90),
    as_of: datetime | None = None,
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0, le=10000),
    db: Session = Depends(get_db),
):
    since, as_of = resolve_window(days, as_of)

    summary_row = db.execute(
        session_summary_query(since, as_of).where(
            events.session_id == session_id
        )
    ).one_or_none()

    if summary_row is None:
        raise HTTPException(
            status_code=404,
            detail="No session activity in selected period",
        )

    campaigns = load_summary_campaigns(
        db,
        [session_id],
        since,
        as_of,
    ).get(session_id, [])

    summary = build_summary(
        summary_row,
        campaigns,
    )

    conditions = (
        events.session_id == session_id,
        *window_conditions(since, as_of),
    )

    rows = db.execute(
        select(
            events.created_at.label("recorded_at"),
            events.event_type,
            events.event_target,
            events.device_type,
            events.referrer_domain,
            events.utm_source,
            events.utm_medium,
            events.utm_campaign,
            events.scroll_depth,

            Campaign.id.label("campaign_id"),
            Campaign.company,
            Campaign.role,
        )
        .outerjoin(
            Campaign,
            events.campaign_id == Campaign.id,
        )
        .where(
            *conditions,
            events.event_type.not_in(
                ("active_duration", "scroll_depth")
            ),
        )
        .order_by(
            events.created_at.asc(),
            events.id.asc(),
        )
        .limit(limit + 1)
        .offset(offset)
    ).all()

    activity = []

    for row in rows[:limit]:
        campaign = None

        if row.campaign_id is not None:
            campaign = SessionCampaign(
                campaign_id=row.campaign_id,
                company=row.company,
                role=row.role,
            )

        activity.append(
            SessionActivityEvent(
                recorded_at=row.recorded_at,
                event_type=row.event_type,
                event_target=row.event_target,
                device_type=row.device_type,
                referrer_domain=row.referrer_domain,
                utm_source=row.utm_source,
                utm_medium=row.utm_medium,
                utm_campaign=row.utm_campaign,
                scroll_depth=row.scroll_depth,
                campaign=campaign,
            )
        )

    return SessionTimelineResponse(
        days=days,
        since=since,
        as_of=as_of,
        limit=limit,
        offset=offset,
        has_more=len(rows) > limit,
        summary=summary,
        campaigns=campaigns,

        duration_event_count=summary.duration_event_count,

        events=activity,
    )

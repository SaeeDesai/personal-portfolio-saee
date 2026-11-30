import logging
import os
import secrets

from datetime import datetime, timedelta, timezone
from uuid import UUID

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    HTTPException,
    Query,
    Request,
    Response,
)

from sqlalchemy import delete, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from backend.auth import (
    hash_token,
    require_admin,
    verify_auth_origin,
)
from backend.database import get_db
from backend.introduction_schemas import (
    CONSENT_VERSION,
    INTRODUCTION_RETENTION_DAYS,
    MAX_ASSOCIATED_EVENTS,
    IntroductionActivityEvent,
    IntroductionActivityResponse,
    IntroductionCreate,
    IntroductionDeletion,
    IntroductionListResponse,
    IntroductionReceipt,
    IntroductionResponse,
)
from backend.maintenance import maybe_cleanup
from backend.models import (
    AnalyticsEvent,
    Campaign,
    ProfessionalIntroduction,
)
from backend.security import (
    enforce_introduction_rate_limit,
    enforce_introduction_deletion_rate_limit,
    verify_event_origin,
)


router = APIRouter(tags=["Professional Introductions"])

admin_router = APIRouter(
    prefix="/analytics/introductions",
    tags=["Professional Introductions"],
    dependencies=[Depends(require_admin)],
)


def schedule_cleanup(background_tasks):
    if os.getenv("APP_ENV") != "development":
        background_tasks.add_task(_cleanup_safely)


def _cleanup_safely():
    try:
        maybe_cleanup()
    except Exception:
        logging.getLogger(__name__).error(
            "Scheduled maintenance failed"
        )


def browser_privacy_signal(request):
    return (
        request.headers.get("sec-gpc") == "1"
        or request.headers.get("dnt") == "1"
    )


@router.post(
    "/introductions",
    response_model=IntroductionReceipt,
    status_code=201,
    dependencies=[
        Depends(verify_event_origin),
        Depends(enforce_introduction_rate_limit),
    ],
)
def create_introduction(
    payload: IntroductionCreate,
    request: Request,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
):
    now = datetime.now(timezone.utc)

    expires_at = now + timedelta(
        days=INTRODUCTION_RETENTION_DAYS
    )

    deletion_code = "ppi_" + secrets.token_urlsafe(32)

    association_allowed = (
        payload.association_consent
        and payload.session_id is not None
        and not browser_privacy_signal(request)
    )

    captured_ids = []

    try:
        if association_allowed:
            captured_ids = list(
                db.scalars(
                    select(AnalyticsEvent.id)
                    .where(
                        AnalyticsEvent.session_id == payload.session_id,
                        AnalyticsEvent.created_at <= now,
                        AnalyticsEvent.created_at >= (
                            now - timedelta(days=90)
                        ),
                    )
                    .order_by(
                        AnalyticsEvent.created_at.desc(),
                        AnalyticsEvent.id.desc(),
                    )
                    .limit(MAX_ASSOCIATED_EVENTS)
                ).all()
            )

        introduction = ProfessionalIntroduction(
            organization=payload.organization,
            professional_role=payload.professional_role,
            organization_domain=payload.organization_domain,
            consent_version=CONSENT_VERSION,
            association_consented=payload.association_consent,
            associated_event_ids=captured_ids,
            deletion_token_hash=hash_token(deletion_code),
            created_at=now,
            expires_at=expires_at,
        )

        db.add(introduction)
        db.commit()

    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(
            status_code=503,
            detail="Unable to save introduction",
        )

    schedule_cleanup(background_tasks)

    return IntroductionReceipt(
        deletion_code=deletion_code,
        expires_at=expires_at,
        associated_event_count=len(captured_ids),
    )


@router.post(
    "/introductions/delete",
    status_code=204,
    dependencies=[
        Depends(verify_event_origin),
        Depends(enforce_introduction_deletion_rate_limit),
    ],
)
def visitor_delete_introduction(
    payload: IntroductionDeletion,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
):
    try:
        db.execute(
            delete(ProfessionalIntroduction).where(
                ProfessionalIntroduction.deletion_token_hash
                == hash_token(payload.deletion_code)
            )
        )

        db.commit()

    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(
            status_code=503,
            detail="Unable to process deletion",
        )

    schedule_cleanup(background_tasks)

    # Identical response for unknown and previously used codes.
    # Deletion is idempotent.
    return Response(status_code=204)


def get_active_introduction(db, introduction_id):
    introduction = db.scalar(
        select(ProfessionalIntroduction).where(
            ProfessionalIntroduction.id == introduction_id,
            ProfessionalIntroduction.expires_at
            > datetime.now(timezone.utc),
        )
    )

    if introduction is None:
        raise HTTPException(
            status_code=404,
            detail="Introduction not found",
        )

    return introduction


def to_response(introduction):
    return IntroductionResponse(
        id=introduction.id,
        organization=introduction.organization,
        professional_role=introduction.professional_role,
        organization_domain=introduction.organization_domain,
        consent_version=introduction.consent_version,
        association_consented=introduction.association_consented,
        associated_event_count=len(
            introduction.associated_event_ids
        ),
        created_at=introduction.created_at,
        expires_at=introduction.expires_at,
    )


@admin_router.get(
    "",
    response_model=IntroductionListResponse,
)
def list_introductions(
    background_tasks: BackgroundTasks,
    limit: int = Query(default=20, ge=1, le=50),
    offset: int = Query(default=0, ge=0, le=10000),
    db: Session = Depends(get_db),
):
    introductions = list(
        db.scalars(
            select(ProfessionalIntroduction)
            .where(
                ProfessionalIntroduction.expires_at
                > datetime.now(timezone.utc)
            )
            .order_by(
                ProfessionalIntroduction.created_at.desc(),
                ProfessionalIntroduction.id.desc(),
            )
            .offset(offset)
            .limit(limit + 1)
        ).all()
    )

    schedule_cleanup(background_tasks)

    return IntroductionListResponse(
        limit=limit,
        offset=offset,
        has_more=len(introductions) > limit,
        introductions=[
            to_response(introduction)
            for introduction in introductions[:limit]
        ],
    )


@admin_router.get(
    "/{introduction_id}/activity",
    response_model=IntroductionActivityResponse,
)
def introduction_activity(
    introduction_id: UUID,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
):
    introduction = get_active_introduction(
        db, introduction_id
    )

    captured_ids = introduction.associated_event_ids
    events = []

    if introduction.association_consented and captured_ids:
        rows = db.execute(
            select(
                AnalyticsEvent,
                Campaign.company,
                Campaign.role,
            )
            .outerjoin(
                Campaign,
                Campaign.id == AnalyticsEvent.campaign_id,
            )
            .where(
                AnalyticsEvent.id.in_(captured_ids),
                AnalyticsEvent.created_at <= introduction.created_at,
                AnalyticsEvent.created_at >= (
                    datetime.now(timezone.utc)
                    - timedelta(days=90)
                ),
            )
            .order_by(
                AnalyticsEvent.created_at.asc(),
                AnalyticsEvent.id.asc(),
            )
        ).all()

        events = [
            IntroductionActivityEvent(
                recorded_at=event.created_at,
                event_type=event.event_type,
                event_target=event.event_target,
                scroll_depth=event.scroll_depth,
                active_seconds=event.active_seconds,
                campaign_company=company,
                campaign_role=role,
            )
            for event, company, role in rows
        ]

    schedule_cleanup(background_tasks)

    return IntroductionActivityResponse(
        introduction_id=introduction.id,
        association_consented=introduction.association_consented,
        association_cutoff=introduction.created_at,
        captured_event_count=len(captured_ids),
        retained_event_count=len(events),
        events=events,
    )


@admin_router.delete(
    "/{introduction_id}",
    status_code=204,
    dependencies=[Depends(verify_auth_origin)],
)
def admin_delete_introduction(
    introduction_id: UUID,
    db: Session = Depends(get_db),
):
    try:
        db.execute(
            delete(ProfessionalIntroduction).where(
                ProfessionalIntroduction.id == introduction_id
            )
        )

        db.commit()

    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(
            status_code=503,
            detail="Unable to process deletion",
        )

    return Response(status_code=204)

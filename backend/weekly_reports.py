"""Aggregate completed calendar-week portfolio reports."""

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from sqlalchemy import distinct, func, select

from backend.analytics import CLICK_EVENTS
from backend.models import AnalyticsEvent, Campaign
from backend.notification_config import REPORT_TIMEZONE


MAX_REPORT_CAMPAIGNS = 10
MAX_REPORT_PROJECTS = 5

REPORT_DASHBOARD_URL = (
    "https://portfoliopulse-rev3.onrender.com/dashboard"
)


@dataclass(frozen=True)
class WeekWindow:
    start: datetime
    end: datetime

    @property
    def start_date(self):
        return self.start.astimezone(
            REPORT_TIMEZONE
        ).date()

    @property
    def end_date(self):
        return (
            self.end.astimezone(REPORT_TIMEZONE).date()
            - timedelta(days=1)
        )

    @property
    def label(self):
        return (
            f"{self.start_date.isoformat()} to "
            f"{self.end_date.isoformat()}"
        )


def completed_week_windows(now):
    """Return the latest completed week and its predecessor."""

    if now.tzinfo is None or now.utcoffset() is None:
        raise ValueError(
            "Timezone-aware report timestamp required"
        )

    local = now.astimezone(REPORT_TIMEZONE)

    current_monday = (
        local - timedelta(days=local.weekday())
    ).replace(
        hour=0,
        minute=0,
        second=0,
        microsecond=0,
    )

    previous_monday = (
        current_monday - timedelta(days=7)
    )

    earlier_monday = (
        previous_monday - timedelta(days=7)
    )

    latest = WeekWindow(
        start=previous_monday.astimezone(timezone.utc),
        end=current_monday.astimezone(timezone.utc),
    )

    preceding = WeekWindow(
        start=earlier_monday.astimezone(timezone.utc),
        end=previous_monday.astimezone(timezone.utc),
    )

    return latest, preceding


def percentage(numerator, denominator):
    return (
        round(numerator / denominator * 100, 2)
        if denominator
        else 0.0
    )


def relative_change(current, previous):
    if previous == 0:
        if current == 0:
            return "No activity in either week"

        return "New activity - no previous baseline"

    change = (current - previous) / previous * 100

    if change == 0:
        return "No change"

    return f"{change:+.1f}%"


def rate_change(
    current_rate,
    previous_rate,
    current_sessions,
    previous_sessions,
):
    if not current_sessions or not previous_sessions:
        return "Comparison unavailable"

    change = current_rate - previous_rate

    if change == 0:
        return "No change"

    return f"{change:+.2f} percentage points"


def duration_label(seconds):
    seconds = max(0, int(round(seconds)))

    hours, remainder = divmod(seconds, 3600)
    minutes, seconds = divmod(remainder, 60)

    if hours:
        return f"{hours}h {minutes}m {seconds}s"

    if minutes:
        return f"{minutes}m {seconds}s"

    return f"{seconds}s"


def report_label(value):
    if not value:
        return "Unspecified"

    # Prevent multiline labels from altering email structure.
    return " ".join(value.split())[:150]


def period_filter(window):
    return (
        AnalyticsEvent.created_at >= window.start,
        AnalyticsEvent.created_at < window.end,
    )


def aggregate_week(db, window):
    events = AnalyticsEvent

    def count_event(kind):
        return func.count(events.id).filter(
            events.event_type == kind
        ).label(kind)

    row = db.execute(
        select(
            func.count(
                distinct(events.session_id)
            ).label("sessions"),

            func.count(
                distinct(events.session_id)
            ).filter(
                events.event_type.in_(CLICK_EVENTS)
            ).label("engaged_sessions"),

            count_event("page_view"),
            count_event("resume_click"),
            count_event("project_click"),
            count_event("github_click"),
            count_event("publication_click"),
            count_event("contact_click"),

            func.coalesce(
                func.sum(events.active_seconds).filter(
                    events.event_type == "active_duration"
                ),
                0,
            ).label("active_seconds"),
        )
        .where(*period_filter(window))
    ).one()

    sessions = int(row.sessions)

    return {
        "sessions": sessions,
        "engaged_sessions": int(row.engaged_sessions),
        "page_views": int(row.page_view),
        "resume_clicks": int(row.resume_click),
        "project_clicks": int(row.project_click),
        "github_clicks": int(row.github_click),
        "publication_clicks": int(row.publication_click),
        "contact_clicks": int(row.contact_click),
        "total_active_seconds": int(row.active_seconds),
        "avg_active_seconds_per_session": (
            round(row.active_seconds / sessions, 2)
            if sessions
            else 0.0
        ),
        "engagement_rate": percentage(
            row.engaged_sessions,
            sessions,
        ),
    }


def aggregate_campaigns(db, window):
    events = AnalyticsEvent

    metrics = (
        select(
            events.campaign_id.label("campaign_id"),

            func.count(
                distinct(events.session_id)
            ).label("sessions"),

            func.count(events.id).filter(
                events.event_type == "resume_click"
            ).label("resume_clicks"),

            func.count(
                distinct(events.session_id)
            ).filter(
                events.event_type == "resume_click"
            ).label("resume_sessions"),
        )
        .where(
            *period_filter(window),
            events.campaign_id.is_not(None),
        )
        .group_by(events.campaign_id)
        .subquery()
    )

    rows = db.execute(
        select(
            Campaign.company,
            Campaign.role,
            metrics.c.sessions,
            metrics.c.resume_clicks,
            metrics.c.resume_sessions,
        )
        .join(
            metrics,
            metrics.c.campaign_id == Campaign.id,
        )
        .order_by(
            metrics.c.resume_clicks.desc(),
            metrics.c.sessions.desc(),
            Campaign.company.asc(),
            Campaign.role.asc(),
            Campaign.id.asc(),
        )
        .limit(MAX_REPORT_CAMPAIGNS + 1)
    ).all()

    campaigns = [
        {
            "company": report_label(row.company),
            "role": report_label(row.role),
            "sessions": int(row.sessions),
            "resume_clicks": int(row.resume_clicks),
            "resume_conversion_rate": percentage(
                row.resume_sessions,
                row.sessions,
            ),
        }
        for row in rows[:MAX_REPORT_CAMPAIGNS]
    ]

    return {
        "items": campaigns,
        "truncated": len(rows) > MAX_REPORT_CAMPAIGNS,
    }


def aggregate_projects(db, window):
    events = AnalyticsEvent

    clicks = func.count(events.id).label("clicks")

    rows = db.execute(
        select(
            events.event_target,
            clicks,
        )
        .where(
            *period_filter(window),
            events.event_type == "project_click",
        )
        .group_by(events.event_target)
        .order_by(
            clicks.desc(),
            events.event_target.asc().nulls_last(),
        )
        .limit(MAX_REPORT_PROJECTS)
    ).all()

    return [
        {
            "project": report_label(row.event_target),
            "clicks": int(row.clicks),
        }
        for row in rows
    ]


def build_weekly_report(db, now):
    latest, preceding = completed_week_windows(now)

    return {
        "period": latest,
        "comparison_period": preceding,
        "current": aggregate_week(db, latest),
        "previous": aggregate_week(db, preceding),
        "campaigns": aggregate_campaigns(db, latest),
        "projects": aggregate_projects(db, latest),
    }


def format_weekly_email(report):
    current = report["current"]
    previous = report["previous"]

    period = report["period"]
    preceding = report["comparison_period"]

    lines = [
        "Your PortfolioPulse weekly report",
        "",
        f"Reporting period: {period.label}",
        "Time zone: America/Chicago (Central Time)",
        f"Comparison period: {preceding.label}",
        "",
        "ENGAGEMENT OVERVIEW",
        "",
    ]

    for key, label in (
        ("sessions", "Recorded sessions"),
        ("page_views", "Page views"),
        ("resume_clicks", "Resume clicks"),
        ("project_clicks", "Project clicks"),
        ("publication_clicks", "Publication clicks"),
        ("github_clicks", "GitHub clicks"),
        ("contact_clicks", "Contact clicks"),
    ):
        change = relative_change(
            current[key],
            previous[key],
        )

        lines.append(
            f"- {label}: {current[key]} "
            f"(previous: {previous[key]}; {change})"
        )

    engagement_change = rate_change(
        current["engagement_rate"],
        previous["engagement_rate"],
        current["sessions"],
        previous["sessions"],
    )

    engagement = (
        f'{current["engagement_rate"]:.2f}%'
        if current["sessions"]
        else "N/A - no recorded sessions"
    )

    previous_engagement = (
        f'{previous["engagement_rate"]:.2f}%'
        if previous["sessions"]
        else "N/A"
    )

    lines.extend([
        "",
        f"- Engaged session rate: {engagement}",
        f"  Previous: {previous_engagement}; "
        f"{engagement_change}",

        "- Average estimated active time per session: "
        + (
            duration_label(
                current["avg_active_seconds_per_session"]
            )
            if current["sessions"]
            else "N/A"
        ),

        "- Total estimated active time: "
        + duration_label(
            current["total_active_seconds"]
        ),

        "",
        "CAMPAIGN PERFORMANCE",
        "",
    ])

    campaigns = report["campaigns"]["items"]

    if not campaigns:
        lines.append(
            "No recorded managed campaign activity."
        )

    for campaign in campaigns:
        lines.append(
            f'- {campaign["company"]} / {campaign["role"]}'
        )

        lines.append(
            f'  Sessions: {campaign["sessions"]}; '
            f'Resume clicks: {campaign["resume_clicks"]}; '
            f'Resume conversion: '
            f'{campaign["resume_conversion_rate"]:.2f}%'
        )

    if report["campaigns"]["truncated"]:
        lines.append(
            "Showing the top 10 campaigns by resume clicks "
            "and sessions."
        )

    lines.extend([
        "",
        "MOST EXPLORED PROJECTS",
        "",
    ])

    if not report["projects"]:
        lines.append("No recorded project clicks.")

    for project in report["projects"]:
        lines.append(
            f'- {project["project"]}: '
            f'{project["clicks"]} recorded clicks'
        )

    lines.extend([
        "",
        "View your private dashboard:",
        REPORT_DASHBOARD_URL,
        "",
        "Metrics reflect retained recorded activity, "
        "not unique people. Sessions can appear in more "
        "than one campaign or reporting period.",
        "",
        "Recorded interactions do not establish visitor "
        "identity, completed downloads or recruitment intent.",
        "",
        "Active time is estimated. Professional introduction "
        "details are excluded from this report.",
    ])

    return {
        "subject": (
            "PortfolioPulse | Weekly report | "
            + period.label
        ),
        "body": "\n".join(lines),
    }

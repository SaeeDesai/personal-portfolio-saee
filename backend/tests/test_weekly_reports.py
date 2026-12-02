import os
import secrets

from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest

from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.orm import sessionmaker

from backend.models import AnalyticsEvent, Campaign
from backend.weekly_reports import (
    aggregate_campaigns,
    aggregate_projects,
    aggregate_week,
    build_weekly_report,
    completed_week_windows,
    duration_label,
    format_weekly_email,
    rate_change,
    relative_change,
    report_label,
)


NOW = datetime(
    2026, 12, 1, 18, 0,
    tzinfo=timezone.utc,
)


@pytest.fixture
def weekly_db():
    url = make_url(
        os.environ["TEST_DATABASE_URL"]
    )

    assert url.host in {
        "localhost", "127.0.0.1"
    }

    assert url.database == "portfoliopulse_test"

    engine = create_engine(
        url,
        hide_parameters=True,
    )

    connection = engine.connect()
    transaction = connection.begin()

    factory = sessionmaker(
        bind=connection,
        join_transaction_mode="create_savepoint",
        expire_on_commit=False,
    )

    try:
        with factory() as db:
            yield db

    finally:
        transaction.rollback()
        connection.close()
        engine.dispose()


def campaign(db, company="Synthetic Company"):
    row = Campaign(
        company=company,
        role="ML Engineer",
        channel="recruiter_outreach",
        public_token=(
            "pp_" + secrets.token_urlsafe(32)
        ),
    )

    db.add(row)
    db.flush()

    return row


def event(
    db,
    when,
    kind,
    session=None,
    campaign_id=None,
    target=None,
    active_seconds=None,
):
    row = AnalyticsEvent(
        session_id=session or uuid4(),
        campaign_id=campaign_id,
        event_type=kind,
        event_target=target,
        active_seconds=active_seconds,
        page_path="/personal-portfolio-saee/",
        created_at=when,
    )

    db.add(row)
    db.flush()

    return row


def test_completed_calendar_week():
    current, previous = completed_week_windows(NOW)

    assert current.start == datetime(
        2026, 11, 23, 6,
        tzinfo=timezone.utc,
    )

    assert current.end == datetime(
        2026, 11, 30, 6,
        tzinfo=timezone.utc,
    )

    assert current.label == (
        "2026-11-23 to 2026-11-29"
    )

    assert previous.label == (
        "2026-11-16 to 2026-11-22"
    )

    assert previous.end == current.start


def test_monday_midnight_boundary():
    now = datetime(
        2026, 11, 30, 6,
        tzinfo=timezone.utc,
    )

    current, _ = completed_week_windows(now)

    assert current.end == now


def test_sunday_still_in_current_week():
    now = datetime(
        2026, 11, 30, 5, 59,
        tzinfo=timezone.utc,
    )

    current, _ = completed_week_windows(now)

    assert current.label == (
        "2026-11-16 to 2026-11-22"
    )


@pytest.mark.parametrize(
    "now, hours",
    [
        (
            datetime(
                2026, 3, 10, 12,
                tzinfo=timezone.utc,
            ),
            167,
        ),
        (
            datetime(
                2026, 11, 3, 12,
                tzinfo=timezone.utc,
            ),
            169,
        ),
        (NOW, 168),
    ],
)
def test_dst_week_length(now, hours):
    current, _ = completed_week_windows(now)

    assert current.end - current.start == (
        timedelta(hours=hours)
    )


def test_naive_datetime_rejected():
    with pytest.raises(ValueError):
        completed_week_windows(
            datetime(2026, 12, 1)
        )


@pytest.mark.parametrize(
    "current, previous, expected",
    [
        (15, 10, "+50.0%"),
        (5, 10, "-50.0%"),
        (0, 10, "-100.0%"),
        (10, 10, "No change"),
        (0, 0, "No activity in either week"),
        (
            5, 0,
            "New activity - no previous baseline",
        ),
    ],
)
def test_relative_change(
    current, previous, expected
):
    assert relative_change(
        current, previous
    ) == expected


@pytest.mark.parametrize(
    "current, previous, cs, ps, expected",
    [
        (
            75, 50, 4, 2,
            "+25.00 percentage points",
        ),
        (
            25, 50, 4, 2,
            "-25.00 percentage points",
        ),
        (50, 50, 4, 2, "No change"),
        (0, 50, 0, 2, "Comparison unavailable"),
        (50, 0, 4, 0, "Comparison unavailable"),
    ],
)
def test_rate_change(
    current, previous, cs, ps, expected
):
    assert rate_change(
        current, previous, cs, ps
    ) == expected


@pytest.mark.parametrize(
    "seconds, expected",
    [
        (0, "0s"),
        (42, "42s"),
        (102, "1m 42s"),
        (3723, "1h 2m 3s"),
    ],
)
def test_duration_label(seconds, expected):
    assert duration_label(seconds) == expected


def test_report_label_normalization():
    assert report_label(
        "Synthetic\n  Company"
    ) == "Synthetic Company"

    assert report_label(None) == "Unspecified"

    assert len(report_label("x" * 200)) == 150


def test_empty_week(weekly_db):
    report = build_weekly_report(weekly_db, NOW)

    assert all(
        value == 0
        for value in report["current"].values()
    )

    assert report["campaigns"]["items"] == []
    assert report["projects"] == []

    email = format_weekly_email(report)

    assert "Recorded sessions: 0" in email["body"]

    assert (
        "No activity in either week"
        in email["body"]
    )

    assert (
        "N/A - no recorded sessions"
        in email["body"]
    )


def test_half_open_calendar_boundaries(weekly_db):
    current, previous = completed_week_windows(NOW)

    for timestamp in (
        current.start - timedelta(microseconds=1),
        current.start,
        current.end - timedelta(microseconds=1),
        current.end,
    ):
        event(
            weekly_db,
            timestamp,
            "page_view",
        )

    assert aggregate_week(
        weekly_db, current
    )["page_views"] == 2

    assert aggregate_week(
        weekly_db, previous
    )["page_views"] == 1


def test_weekly_metric_definitions(weekly_db):
    current, _ = completed_week_windows(NOW)

    when = current.start + timedelta(hours=1)

    first = uuid4()
    second = uuid4()

    for kind in (
        "page_view",
        "resume_click",
        "resume_click",
        "project_click",
        "github_click",
        "publication_click",
        "contact_click",
    ):
        event(
            weekly_db,
            when,
            kind,
            session=first,
        )

    event(
        weekly_db,
        when,
        "active_duration",
        session=first,
        active_seconds=60,
    )

    event(
        weekly_db,
        when,
        "page_view",
        session=second,
    )

    metrics = aggregate_week(
        weekly_db, current
    )

    assert metrics == {
        "sessions": 2,
        "engaged_sessions": 1,
        "page_views": 2,
        "resume_clicks": 2,
        "project_clicks": 1,
        "github_clicks": 1,
        "publication_clicks": 1,
        "contact_clicks": 1,
        "total_active_seconds": 60,
        "avg_active_seconds_per_session": 30.0,
        "engagement_rate": 50.0,
    }


def test_comparison_uses_preceding_week(weekly_db):
    current, previous = completed_week_windows(NOW)

    event(weekly_db, previous.start, "page_view")

    for _ in range(2):
        event(weekly_db, current.start, "page_view")

    report = build_weekly_report(
        weekly_db, NOW
    )

    assert report["current"]["page_views"] == 2
    assert report["previous"]["page_views"] == 1

    assert (
        "Page views: 2 (previous: 1; +100.0%)"
        in format_weekly_email(report)["body"]
    )


def test_campaign_conversion_and_archived_history(
    weekly_db
):
    current, _ = completed_week_windows(NOW)

    first = campaign(weekly_db)
    first.archived_at = NOW

    weekly_db.flush()

    clicked = uuid4()

    for _ in range(3):
        event(
            weekly_db,
            current.start,
            "resume_click",
            session=clicked,
            campaign_id=first.id,
        )

    event(
        weekly_db,
        current.start,
        "page_view",
        campaign_id=first.id,
    )

    event(
        weekly_db,
        current.start,
        "resume_click",
    )

    result = aggregate_campaigns(
        weekly_db, current
    )

    assert result["truncated"] is False

    assert result["items"] == [{
        "company": "Synthetic Company",
        "role": "ML Engineer",
        "sessions": 2,
        "resume_clicks": 3,
        "resume_conversion_rate": 50.0,
    }]


def test_campaign_report_bounded(weekly_db):
    current, _ = completed_week_windows(NOW)

    for index in range(12):
        row = campaign(
            weekly_db,
            f"Synthetic {index:02d}",
        )

        event(
            weekly_db,
            current.start,
            "page_view",
            campaign_id=row.id,
        )

    result = aggregate_campaigns(
        weekly_db, current
    )

    assert len(result["items"]) == 10
    assert result["truncated"] is True

    assert [
        row["company"]
        for row in result["items"]
    ] == [
        f"Synthetic {i:02d}"
        for i in range(10)
    ]


def test_projects_ranked_and_bounded(weekly_db):
    current, _ = completed_week_windows(NOW)

    for index in range(1, 8):
        for _ in range(index):
            event(
                weekly_db,
                current.start,
                "project_click",
                target=f"Project {index}",
            )

    projects = aggregate_projects(
        weekly_db, current
    )

    assert len(projects) == 5

    assert [
        row["clicks"] for row in projects
    ] == [7, 6, 5, 4, 3]


def test_weekly_email_privacy(weekly_db):
    current, _ = completed_week_windows(NOW)

    row = campaign(weekly_db)

    session = uuid4()

    event(
        weekly_db,
        current.start,
        "resume_click",
        session=session,
        campaign_id=row.id,
    )

    email = format_weekly_email(
        build_weekly_report(weekly_db, NOW)
    )

    body = email["body"]

    assert email["subject"].startswith(
        "PortfolioPulse | Weekly report | "
    )

    assert len(email["subject"]) <= 150
    assert len(body) <= 15000

    assert "Synthetic Company" in body

    assert str(session) not in body
    assert str(row.id) not in body
    assert row.public_token not in body

    assert "visitor identity" in body

    assert (
        "Professional introduction details are excluded"
        in body
    )

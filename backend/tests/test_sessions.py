import os
import secrets
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.orm import sessionmaker

from backend.auth import COOKIE_NAME, hash_token
from backend.campaign_schemas import generate_campaign_token
from backend.database import get_db
from backend.main import app
from backend.models import AdminSession, AnalyticsEvent, Campaign


@pytest.fixture
def session_test_db():
    url = make_url(os.environ["TEST_DATABASE_URL"])

    assert url.database == "portfoliopulse_test"
    assert url.host in {"localhost", "127.0.0.1"}

    engine = create_engine(url)
    connection = engine.connect()
    transaction = connection.begin()

    TestSession = sessionmaker(
        bind=connection,
        join_transaction_mode="create_savepoint",
    )

    def override_get_db():
        with TestSession() as db:
            yield db

    previous_override = app.dependency_overrides.get(get_db)
    app.dependency_overrides[get_db] = override_get_db

    try:
        yield TestSession

    finally:
        if previous_override is None:
            app.dependency_overrides.pop(get_db, None)
        else:
            app.dependency_overrides[get_db] = previous_override

        transaction.rollback()
        connection.close()
        engine.dispose()


@pytest.fixture
def seeded_activity(session_test_db):
    as_of = datetime.now(timezone.utc) - timedelta(minutes=1)
    base = as_of - timedelta(minutes=10)

    session_a = uuid4()
    session_b = uuid4()
    session_c = uuid4()
    session_d = uuid4()
    duration_only = uuid4()
    outside_window = uuid4()

    campaign_a = uuid4()
    campaign_b = uuid4()

    token = secrets.token_urlsafe(32)

    with session_test_db() as db:
        db.add(
            AdminSession(
                token_hash=hash_token(token),
                expires_at=(
                    datetime.now(timezone.utc)
                    + timedelta(hours=1)
                ),
            )
        )

        db.add_all([
            Campaign(
                id=campaign_a,
                public_token=generate_campaign_token(),
                company="<b>Example Company A</b>",
                role="Synthetic AI Engineer",
                channel="job_application",
            ),
            Campaign(
                id=campaign_b,
                public_token=generate_campaign_token(),
                company="Example Company B",
                role="Synthetic Research Engineer",
                channel="recruiter_outreach",
                archived_at=as_of,
            ),
        ])

        db.flush()

        def add_event(
            session_id,
            event_type,
            when,
            campaign_id=None,
            **kwargs,
        ):
            db.add(
                AnalyticsEvent(
                    session_id=session_id,
                    campaign_id=campaign_id,
                    event_type=event_type,
                    page_path="/personal-portfolio-saee/",
                    device_type="desktop",
                    created_at=when,
                    **kwargs,
                )
            )

        # A: exclusively associated with Campaign A.

        add_event(
            session_a, "page_view", base, campaign_a,
            referrer_domain="linkedin.com",
        )

        add_event(
            session_a, "resume_click",
            base + timedelta(seconds=1), campaign_a,
            event_target="resume",
        )

        add_event(
            session_a, "project_click",
            base + timedelta(seconds=1), campaign_a,
            event_target="synthetic_project",
        )

        add_event(
            session_a, "active_duration",
            base + timedelta(seconds=15), campaign_a,
            active_seconds=15,
        )

        add_event(
            session_a, "active_duration",
            base + timedelta(seconds=30), campaign_a,
            active_seconds=15,
        )

        add_event(
            session_a, "scroll_depth",
            base + timedelta(seconds=31), campaign_a,
            scroll_depth=50,
        )

        # B: mixed campaign associations.

        add_event(
            session_b, "page_view", base, campaign_a,
            referrer_domain="linkedin.com",
        )

        add_event(
            session_b, "resume_click",
            base + timedelta(seconds=32), campaign_b,
            event_target="resume",
        )

        # C: tagged and untagged activity.

        add_event(
            session_c, "page_view", base, campaign_a,
        )

        add_event(
            session_c, "page_view",
            base + timedelta(seconds=33),
        )

        # D: entirely unattributed.

        add_event(
            session_d, "page_view",
            base + timedelta(seconds=34),
        )

        # Session containing only duration reports.

        add_event(
            duration_only, "active_duration",
            base + timedelta(seconds=35),
            active_seconds=20,
        )

        # Out-of-window records must not affect summaries.

        add_event(
            session_a, "page_view",
            as_of - timedelta(days=10), campaign_b,
        )

        add_event(
            session_a, "page_view",
            as_of + timedelta(seconds=1), campaign_b,
        )

        add_event(
            outside_window, "page_view",
            as_of - timedelta(days=10),
        )

        db.commit()

    with TestClient(app) as client:
        client.cookies.set(COOKIE_NAME, token)

        yield {
            "client": client,
            "as_of": as_of.isoformat(),
            "session_a": session_a,
            "session_b": session_b,
            "session_c": session_c,
            "session_d": session_d,
            "duration_only": duration_only,
            "outside_window": outside_window,
        }


def list_activity(data, **params):
    return data["client"].get(
        "/analytics/sessions",
        params={
            "days": 7,
            "as_of": data["as_of"],
            **params,
        },
    )


def timeline(data, session_id, **params):
    return data["client"].get(
        f"/analytics/sessions/{session_id}",
        params={
            "days": 7,
            "as_of": data["as_of"],
            **params,
        },
    )


@pytest.mark.parametrize(
    "path",
    [
        "/analytics/sessions",
        f"/analytics/sessions/{uuid4()}",
    ],
)
def test_session_endpoints_require_authentication(
    session_test_db, path
):
    with TestClient(app) as client:
        response = client.get(path)

    assert response.status_code == 401
    assert response.headers["Cache-Control"] == "no-store"


def test_session_endpoints_reject_invalid_cookie(
    session_test_db,
):
    with TestClient(app) as client:
        client.cookies.set(
            COOKIE_NAME,
            "invalid-test-token",
        )

        response = client.get("/analytics/sessions")

    assert response.status_code == 401


def test_session_list_uses_no_store(seeded_activity):
    response = list_activity(seeded_activity)

    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "no-store"


def test_summary_counts_and_duration(seeded_activity):
    data = seeded_activity

    response = timeline(data, data["session_a"])

    assert response.status_code == 200

    summary = response.json()["summary"]

    assert summary["event_count"] == 6
    assert summary["timeline_event_count"] == 3
    assert summary["scroll_event_count"] == 1
    assert summary["duration_event_count"] == 2
    assert summary["recorded_span_seconds"] == 31

    assert summary["event_count"] == (
        summary["timeline_event_count"]
        + summary["scroll_event_count"]
        + summary["duration_event_count"]
    )

    assert summary["page_views"] == 1
    assert summary["resume_clicks"] == 1
    assert summary["project_clicks"] == 1

    assert summary["active_seconds"] == 30
    assert summary["max_scroll_depth"] == 50

    assert summary["referral_sources"] == ["linkedin.com"]
    assert summary["device_types"] == ["desktop"]


@pytest.mark.parametrize(
    "session_key, expected",
    [
        ("session_a", "single_campaign"),
        ("session_b", "mixed"),
        ("session_c", "mixed"),
        ("session_d", "unattributed"),
        ("duration_only", "unattributed"),
    ],
)
def test_attribution_classification(
    seeded_activity, session_key, expected
):
    data = seeded_activity
    response = timeline(data, data[session_key])

    assert response.status_code == 200
    assert response.json()["summary"]["attribution"] == expected


@pytest.mark.parametrize(
    "attribution, expected_keys",
    [
        ("single_campaign", ["session_a"]),
        ("mixed", ["session_b", "session_c"]),
        (
            "unattributed",
            ["session_d", "duration_only"],
        ),
    ],
)
def test_attribution_filters(
    seeded_activity, attribution, expected_keys
):
    data = seeded_activity

    response = list_activity(
        data,
        attribution=attribution,
        limit=50,
    )

    assert response.status_code == 200

    summaries = response.json()["sessions"]

    expected_ids = {
        str(data[key])
        for key in expected_keys
    }

    returned_ids = {
        item["session_id"]
        for item in summaries
    }

    assert expected_ids <= returned_ids

    assert all(
        item["attribution"] == attribution
        for item in summaries
    )


def test_list_and_timeline_share_window(seeded_activity):
    data = seeded_activity

    listed = list_activity(data).json()
    detail = timeline(data, data["session_a"]).json()

    assert listed["since"] == detail["since"]
    assert listed["as_of"] == detail["as_of"]

    listed_summary = next(
        item
        for item in listed["sessions"]
        if item["session_id"] == str(data["session_a"])
    )

    assert listed_summary == detail["summary"]


def test_duration_reports_are_summarized(seeded_activity):
    data = seeded_activity

    body = timeline(data, data["session_a"]).json()

    assert body["duration_event_count"] == 2
    assert body["summary"]["active_seconds"] == 30

    assert len(body["events"]) == 3

    assert all(
        event["event_type"] not in {
            "active_duration", "scroll_depth"
        }
        for event in body["events"]
    )


def test_duration_only_session_has_empty_timeline(
    seeded_activity,
):
    data = seeded_activity

    response = timeline(data, data["duration_only"])

    assert response.status_code == 200

    body = response.json()

    assert body["events"] == []
    assert body["duration_event_count"] == 1
    assert body["summary"]["active_seconds"] == 20


def test_timeline_has_deterministic_event_order(
    seeded_activity,
):
    data = seeded_activity

    body = timeline(data, data["session_a"]).json()

    assert [
        event["event_type"]
        for event in body["events"]
    ] == [
        "page_view",
        "resume_click",
        "project_click",
    ]


def test_timeline_pagination(seeded_activity):
    data = seeded_activity

    first = timeline(
        data, data["session_a"],
        limit=2, offset=0,
    ).json()

    second = timeline(
        data, data["session_a"],
        limit=2, offset=2,
    ).json()

    complete = timeline(
        data, data["session_a"],
    ).json()

    assert first["has_more"] is True
    assert second["has_more"] is False

    assert (
        first["events"] + second["events"]
        == complete["events"]
    )

    assert first["summary"] == second["summary"]


def test_session_list_pagination(seeded_activity):
    data = seeded_activity

    first = list_activity(
        data, limit=2, offset=0,
    ).json()

    second = list_activity(
        data, limit=2, offset=2,
    ).json()

    first_ids = {
        item["session_id"]
        for item in first["sessions"]
    }

    second_ids = {
        item["session_id"]
        for item in second["sessions"]
    }

    assert len(first_ids) == 2
    assert first["has_more"] is True
    assert first_ids.isdisjoint(second_ids)


def test_archived_campaign_association_is_preserved(
    seeded_activity,
):
    data = seeded_activity

    body = timeline(data, data["session_b"]).json()

    assert len(body["campaigns"]) == 2

    assert body["events"][1]["campaign"]["company"] == (
        "Example Company B"
    )


def test_timeline_does_not_expose_tokens_or_internal_event_ids(
    seeded_activity,
):
    data = seeded_activity

    response = timeline(data, data["session_a"])

    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "no-store"

    body = response.json()

    assert "public_token" not in response.text
    assert "token_hash" not in response.text

    assert all(
        "id" not in event
        and "session_id" not in event
        for event in body["events"]
    )

    # API returns metadata as data.
    # Safe DOM rendering is verified separately.
    assert body["campaigns"][0]["company"] == (
        "<b>Example Company A</b>"
    )


@pytest.mark.parametrize(
    "params",
    [
        {"days": 0},
        {"days": 91},
        {"limit": 0},
        {"limit": 51},
        {"offset": -1},
        {"offset": 10001},
        {"attribution": "invalid"},
        {"as_of": "2026-01-01T00:00:00"},
        {"as_of": "2999-01-01T00:00:00Z"},
    ],
)
def test_session_list_validation(seeded_activity, params):
    response = list_activity(seeded_activity, **params)

    assert response.status_code == 422
    assert response.headers["Cache-Control"] == "no-store"


@pytest.mark.parametrize(
    "params",
    [
        {"days": 0},
        {"limit": 101},
        {"offset": -1},
    ],
)
def test_timeline_validation(seeded_activity, params):
    data = seeded_activity

    response = timeline(
        data,
        data["session_a"],
        **params,
    )

    assert response.status_code == 422


def test_unknown_session_returns_404(seeded_activity):
    response = timeline(seeded_activity, uuid4())

    assert response.status_code == 404
    assert response.headers["Cache-Control"] == "no-store"


def test_outside_window_session_returns_404(seeded_activity):
    data = seeded_activity

    response = timeline(data, data["outside_window"])

    assert response.status_code == 404


def test_invalid_session_uuid_returns_422(seeded_activity):
    response = timeline(seeded_activity, "invalid")

    assert response.status_code == 422


def test_empty_session_list(seeded_activity):
    response = list_activity(
        seeded_activity,
        offset=10000,
    )

    assert response.status_code == 200

    body = response.json()

    assert body["sessions"] == []
    assert body["has_more"] is False


def test_session_summary_campaign_metadata(
    seeded_activity,
):
    data = seeded_activity

    response = list_activity(data)

    assert response.status_code == 200

    summaries = {
        row["session_id"]: row
        for row in response.json()["sessions"]
    }

    single = summaries[str(data["session_a"])]
    mixed = summaries[str(data["session_b"])]
    partial = summaries[str(data["session_c"])]
    ordinary = summaries[str(data["session_d"])]

    assert single["attribution"] == "single_campaign"
    assert len(single["campaigns"]) == 1

    assert single["campaigns"][0]["company"] == (
        "<b>Example Company A</b>"
    )

    assert mixed["attribution"] == "mixed"

    assert {
        row["company"]
        for row in mixed["campaigns"]
    } == {
        "<b>Example Company A</b>",
        "Example Company B",
    }

    assert partial["attribution"] == "mixed"
    assert partial["has_unattributed_activity"] is True
    assert len(partial["campaigns"]) == 1

    assert ordinary["campaigns"] == []

    assert "public_token" not in response.text
    assert "token_hash" not in response.text


def test_scroll_only_session_has_empty_timeline(
    seeded_activity,
    session_test_db,
):
    data = seeded_activity

    session_id = uuid4()

    as_of = datetime.fromisoformat(
        data["as_of"]
    )

    base = as_of - timedelta(minutes=5)

    with session_test_db() as db:
        for index, depth in enumerate(
            (25, 50, 75, 100)
        ):
            db.add(
                AnalyticsEvent(
                    session_id=session_id,
                    event_type="scroll_depth",
                    scroll_depth=depth,
                    page_path="/personal-portfolio-saee/",
                    created_at=(
                        base + timedelta(seconds=index)
                    ),
                )
            )

        db.commit()

    response = timeline(data, session_id)

    assert response.status_code == 200

    body = response.json()
    summary = body["summary"]

    assert summary["event_count"] == 4
    assert summary["scroll_event_count"] == 4
    assert summary["timeline_event_count"] == 0
    assert summary["duration_event_count"] == 0
    assert summary["max_scroll_depth"] == 100
    assert summary["recorded_span_seconds"] == 3
    assert summary["active_seconds"] == 0

    assert body["events"] == []
    assert body["has_more"] is False


def test_scroll_events_do_not_consume_page_capacity(
    seeded_activity,
    session_test_db,
):
    data = seeded_activity

    session_id = uuid4()

    as_of = datetime.fromisoformat(
        data["as_of"]
    )

    base = as_of - timedelta(minutes=10)

    kinds = (
        "page_view",
        "scroll_depth",
        "scroll_depth",
        "resume_click",
        "scroll_depth",
        "project_click",
        "active_duration",
    )

    with session_test_db() as db:
        for index, kind in enumerate(kinds):
            db.add(
                AnalyticsEvent(
                    session_id=session_id,
                    event_type=kind,
                    page_path="/personal-portfolio-saee/",
                    created_at=(
                        base + timedelta(seconds=index)
                    ),
                    scroll_depth=(
                        50 if kind == "scroll_depth"
                        else None
                    ),
                    active_seconds=(
                        15 if kind == "active_duration"
                        else None
                    ),
                )
            )

        db.commit()

    first = timeline(
        data,
        session_id,
        limit=2,
        offset=0,
    ).json()

    second = timeline(
        data,
        session_id,
        limit=2,
        offset=2,
    ).json()

    assert [
        row["event_type"]
        for row in first["events"]
    ] == [
        "page_view",
        "resume_click",
    ]

    assert [
        row["event_type"]
        for row in second["events"]
    ] == ["project_click"]

    assert first["has_more"] is True
    assert second["has_more"] is False

    assert first["summary"] == second["summary"]

    assert first["summary"]["event_count"] == 7
    assert first["summary"]["scroll_event_count"] == 3
    assert first["summary"]["timeline_event_count"] == 3
    assert first["summary"]["duration_event_count"] == 1


def test_summarized_events_preserve_campaign_attribution(
    seeded_activity,
    session_test_db,
):
    data = seeded_activity

    existing = timeline(
        data,
        data["session_a"],
    ).json()

    campaign_id = existing["campaigns"][0]["campaign_id"]

    from uuid import UUID

    session_id = uuid4()

    as_of = datetime.fromisoformat(
        data["as_of"]
    )

    base = as_of - timedelta(minutes=5)

    with session_test_db() as db:
        db.add_all([
            AnalyticsEvent(
                session_id=session_id,
                event_type="page_view",
                page_path="/personal-portfolio-saee/",
                created_at=base,
            ),
            AnalyticsEvent(
                session_id=session_id,
                campaign_id=UUID(campaign_id),
                event_type="scroll_depth",
                scroll_depth=75,
                page_path="/personal-portfolio-saee/",
                created_at=(
                    base + timedelta(seconds=10)
                ),
            ),
        ])

        db.commit()

    body = timeline(data, session_id).json()

    assert body["summary"]["attribution"] == "mixed"

    assert body["summary"]["campaign_count"] == 1

    assert body["summary"][
        "has_unattributed_activity"
    ] is True

    assert len(body["summary"]["campaigns"]) == 1

    assert len(body["events"]) == 1

    assert body["events"][0]["campaign"] is None


def test_recorded_span_is_not_estimated_active_time(
    seeded_activity,
):
    data = seeded_activity

    summary = timeline(
        data,
        data["duration_only"],
    ).json()["summary"]

    assert summary["recorded_span_seconds"] == 0
    assert summary["active_seconds"] == 20
    assert summary["duration_event_count"] == 1
    assert summary["timeline_event_count"] == 0

import os
import secrets

from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

import pytest

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import sessionmaker

from backend.database import get_db
from backend.main import app
from backend.models import (
    AnalyticsEvent,
    Campaign,
    EmailDelivery,
    ProfessionalIntroduction,
)
from backend.notification_config import (
    read_notification_settings,
)
from backend.notifications import (
    acknowledge_delivery,
    claim_interactions,
    daily_reservations,
    day_bounds,
    dedup_key,
)


@pytest.fixture
def environment(monkeypatch):
    now = datetime.now(timezone.utc)

    activation = now - timedelta(hours=1)

    token = secrets.token_urlsafe(32)
    secret = secrets.token_urlsafe(32)

    variables = {
        "NOTIFICATIONS_ENABLED": "true",
        "NOTIFY_CAMPAIGN_RESUME": "true",
        "NOTIFY_ORDINARY_RESUME": "false",
        "NOTIFY_INTRODUCTIONS": "true",
        "WEEKLY_REPORTS_ENABLED": "false",
        "NOTIFICATION_SCHEDULER_TOKEN": token,
        "NOTIFICATION_DEDUP_SECRET": secret,
        "NOTIFICATIONS_START_AT":
            activation.isoformat(),
    }

    for name, value in variables.items():
        monkeypatch.setenv(name, value)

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

    TestSession = sessionmaker(
        bind=connection,
        join_transaction_mode="create_savepoint",
        expire_on_commit=False,
    )

    previous = app.dependency_overrides.get(
        get_db
    )

    def override_db():
        with TestSession() as db:
            yield db

    app.dependency_overrides[get_db] = override_db

    try:
        with TestClient(app) as client:
            yield client, TestSession, token, now

    finally:
        if previous is None:
            app.dependency_overrides.pop(
                get_db, None
            )

        else:
            app.dependency_overrides[
                get_db
            ] = previous

        transaction.rollback()
        connection.close()
        engine.dispose()


def add_campaign(factory, company="Synthetic QA"):
    with factory() as db:
        campaign = Campaign(
            public_token=(
                "pp_" + secrets.token_urlsafe(32)
            ),
            company=company,
            role="ML Engineer",
            channel="recruiter_outreach",
        )

        db.add(campaign)
        db.commit()

        return campaign.id


def add_resume(
    factory,
    now,
    campaign_id=None,
    session_id=None,
):
    session_id = session_id or uuid4()

    with factory() as db:
        db.add(
            AnalyticsEvent(
                session_id=session_id,
                campaign_id=campaign_id,
                event_type="resume_click",
                event_target="resume",
                page_path="/personal-portfolio-saee/",
                created_at=now,
            )
        )

        db.commit()

    return session_id


def add_introduction(
    factory,
    now,
    organization="Synthetic Private Organization",
    expired=False,
):
    created = now - timedelta(minutes=1)

    expires = (
        now - timedelta(seconds=1)
        if expired
        else now + timedelta(days=30)
    )

    with factory() as db:
        row = ProfessionalIntroduction(
            organization=organization,
            professional_role="recruiter",
            organization_domain="example.org",
            consent_version="1.0",
            association_consented=False,
            associated_event_ids=[],
            deletion_token_hash=secrets.token_hex(32),
            created_at=created,
            expires_at=expires,
        )

        db.add(row)
        db.commit()

        return row.id


def claim(factory, now):
    with factory() as db:
        return claim_interactions(
            db,
            read_notification_settings(),
            now,
        )


def acknowledge(factory, delivery, outcome, now):
    with factory() as db:
        return acknowledge_delivery(
            db,
            UUID(delivery["claim_id"]),
            outcome,
            now,
        )


def rows(factory, kind=None):
    with factory() as db:
        stmt = select(EmailDelivery)

        if kind:
            stmt = stmt.where(
                EmailDelivery.delivery_type == kind
            )

        return list(db.scalars(stmt))


def test_empty_poll_creates_no_delivery(environment):
    _, factory, _, now = environment

    assert claim(factory, now) is None
    assert rows(factory) == []


def test_campaign_resume_claim(environment):
    _, factory, _, now = environment

    campaign = add_campaign(factory)

    add_resume(factory, now, campaign)

    result = claim(factory, now)

    assert result is not None
    assert "Synthetic QA" in result["body"]
    assert "ML Engineer" in result["body"]

    assert len(rows(
        factory, "interaction_batch"
    )) == 1

    assert len(rows(
        factory, "campaign_resume"
    )) == 1


def test_repeated_campaign_clicks_deduplicated(
    environment
):
    _, factory, _, now = environment

    campaign = add_campaign(factory)

    session = add_resume(
        factory, now, campaign
    )

    for _ in range(3):
        add_resume(
            factory,
            now,
            campaign,
            session,
        )

    delivery = claim(factory, now)

    assert delivery is not None

    assert delivery["body"].count(
        "Campaign resume click:"
    ) == 1

    assert acknowledge(
        factory, delivery, "sent", now
    )

    assert claim(factory, now) is None

    add_resume(
        factory,
        now + timedelta(minutes=1),
        campaign,
        session,
    )

    assert claim(
        factory,
        now + timedelta(minutes=2),
    ) is None


def test_same_session_different_campaigns(
    environment
):
    _, factory, _, now = environment

    first = add_campaign(factory, "Synthetic A")
    second = add_campaign(factory, "Synthetic B")

    session = add_resume(
        factory, now, first
    )

    add_resume(
        factory, now, second, session
    )

    delivery = claim(factory, now)

    assert "Synthetic A" in delivery["body"]
    assert "Synthetic B" in delivery["body"]

    assert len(rows(
        factory, "campaign_resume"
    )) == 2

    assert len(rows(
        factory, "interaction_batch"
    )) == 1


def test_ordinary_resume_disabled(environment):
    _, factory, _, now = environment

    add_resume(factory, now)

    assert claim(factory, now) is None


def test_ordinary_resume_configurable(
    environment,
    monkeypatch,
):
    _, factory, _, now = environment

    monkeypatch.setenv(
        "NOTIFY_ORDINARY_RESUME", "true"
    )

    session = add_resume(factory, now)

    add_resume(
        factory, now, session_id=session
    )

    delivery = claim(factory, now)

    assert (
        "Unattributed resume engagement: 1"
        in delivery["body"]
    )


def test_introduction_email_privacy(environment):
    _, factory, _, now = environment

    introduction = add_introduction(
        factory, now
    )

    delivery = claim(factory, now)

    body = delivery["body"]

    assert (
        "New voluntary professional introductions: 1"
        in body
    )

    assert "Synthetic Private Organization" not in body
    assert "example.org" not in body
    assert str(introduction) not in body
    assert "deletion_token" not in body


def test_deleted_and_expired_introductions_excluded(
    environment
):
    _, factory, _, now = environment

    add_introduction(
        factory, now, expired=True
    )

    removed = add_introduction(factory, now)

    with factory() as db:
        row = db.get(
            ProfessionalIntroduction, removed
        )

        db.delete(row)
        db.commit()

    assert claim(factory, now) is None


def test_historical_events_excluded(environment):
    _, factory, _, now = environment

    campaign = add_campaign(factory)

    add_resume(
        factory,
        now - timedelta(hours=2),
        campaign,
    )

    assert claim(factory, now) is None


def test_lookback_boundary(
    environment,
    monkeypatch,
):
    _, factory, _, now = environment

    monkeypatch.setenv(
        "NOTIFICATIONS_START_AT",
        (
            now - timedelta(days=1)
        ).isoformat(),
    )

    campaign = add_campaign(factory)

    add_resume(
        factory,
        now - timedelta(
            hours=2, seconds=1
        ),
        campaign,
    )

    assert claim(factory, now) is None


def test_outstanding_claim_blocks_second_claim(
    environment
):
    _, factory, _, now = environment

    campaign = add_campaign(factory)

    add_resume(factory, now, campaign)

    assert claim(factory, now) is not None

    add_resume(factory, now, campaign)

    assert claim(factory, now) is None


def test_sent_acknowledgement_idempotent(
    environment
):
    _, factory, _, now = environment

    campaign = add_campaign(factory)

    add_resume(factory, now, campaign)

    delivery = claim(factory, now)

    assert acknowledge(
        factory, delivery, "sent", now
    )

    assert acknowledge(
        factory,
        delivery,
        "pre_send_failure",
        now,
    )

    assert all(
        row.status == "sent"
        for row in rows(factory)
    )


def test_confirmed_pre_send_failure_retries(
    environment
):
    _, factory, _, now = environment

    campaign = add_campaign(factory)

    add_resume(factory, now, campaign)

    first = claim(factory, now)

    acknowledge(
        factory,
        first,
        "pre_send_failure",
        now,
    )

    retry_time = now + timedelta(minutes=1)

    second = claim(factory, retry_time)

    assert second is not None

    assert (
        first["claim_id"] != second["claim_id"]
    )

    member = rows(
        factory, "campaign_resume"
    )[0]

    assert member.attempt_count == 2

    assert member.status == "claimed"


def test_retry_limit(environment):
    _, factory, _, now = environment

    campaign = add_campaign(factory)

    add_resume(factory, now, campaign)

    for i in range(3):
        when = now + timedelta(minutes=i)

        delivery = claim(factory, when)

        assert delivery is not None

        acknowledge(
            factory,
            delivery,
            "pre_send_failure",
            when,
        )

    assert claim(
        factory,
        now + timedelta(minutes=4),
    ) is None

    member = rows(
        factory, "campaign_resume"
    )[0]

    assert member.attempt_count == 3
    assert member.status == "failed"


def test_ambiguous_delivery_not_retried(
    environment
):
    _, factory, _, now = environment

    campaign = add_campaign(factory)

    add_resume(factory, now, campaign)

    delivery = claim(factory, now)

    acknowledge(
        factory, delivery, "ambiguous", now
    )

    assert claim(factory, now) is None

    assert all(
        row.status == "ambiguous"
        for row in rows(factory)
    )


def test_expired_claim_becomes_ambiguous(
    environment
):
    _, factory, _, now = environment

    campaign = add_campaign(factory)

    add_resume(factory, now, campaign)

    assert claim(factory, now) is not None

    assert claim(
        factory,
        now + timedelta(minutes=16),
    ) is None

    assert all(
        row.status == "ambiguous"
        for row in rows(factory)
    )


def test_late_acknowledgement_cannot_reopen_claim(
    environment
):
    _, factory, _, now = environment

    campaign = add_campaign(factory)

    add_resume(factory, now, campaign)

    delivery = claim(factory, now)

    acknowledge(
        factory,
        delivery,
        "pre_send_failure",
        now + timedelta(minutes=16),
    )

    assert all(
        row.status == "ambiguous"
        for row in rows(factory)
    )

    assert claim(
        factory,
        now + timedelta(minutes=17),
    ) is None


def test_daily_reservation_limit(environment):
    _, factory, _, now = environment

    campaign = add_campaign(factory)

    for _ in range(10):
        add_resume(factory, now, campaign)

        delivery = claim(factory, now)

        assert delivery is not None

        acknowledge(
            factory, delivery, "sent", now
        )

    add_resume(factory, now, campaign)

    assert claim(factory, now) is None

    with factory() as db:
        assert daily_reservations(db, now) == 10


@pytest.mark.parametrize(
    "outcome",
    ["pre_send_failure", "ambiguous"],
)
def test_failed_reservations_count_toward_limit(
    environment,
    outcome,
):
    _, factory, _, now = environment

    campaign = add_campaign(factory)

    add_resume(factory, now, campaign)

    delivery = claim(factory, now)

    acknowledge(
        factory, delivery, outcome, now
    )

    with factory() as db:
        assert daily_reservations(db, now) == 1


def test_weekly_reservation_separate(environment):
    _, factory, _, now = environment

    with factory() as db:
        db.add(
            EmailDelivery(
                dedup_key=secrets.token_hex(32),
                delivery_type="weekly_report",
                status="sent",
                claim_id=uuid4(),
                created_at=now,
                claimed_at=now,
                completed_at=now,
                expires_at=now + timedelta(days=90),
                attempt_count=1,
            )
        )

        db.commit()

        assert daily_reservations(db, now) == 0


@pytest.mark.parametrize(
    "when, expected_hours",
    [
        (
            datetime(
                2026, 3, 8, 12,
                tzinfo=timezone.utc,
            ),
            23,
        ),
        (
            datetime(
                2026, 11, 1, 12,
                tzinfo=timezone.utc,
            ),
            25,
        ),
    ],
)
def test_chicago_daylight_saving_boundaries(
    when,
    expected_hours,
):
    start, end = day_bounds(when)

    assert (
        end - start
    ).total_seconds() == (
        expected_hours * 3600
    )


def test_scheduler_authentication(environment):
    client, _, token, _ = environment

    assert client.post(
        "/scheduler/claim"
    ).status_code == 401

    assert client.post(
        "/scheduler/claim",
        headers={
            "Authorization": "Bearer incorrect"
        },
    ).status_code == 401

    response = client.post(
        "/scheduler/claim",
        headers={
            "Authorization": f"Bearer {token}"
        },
    )

    assert response.status_code == 200

    assert response.json() == {
        "delivery": None
    }

    assert response.headers[
        "cache-control"
    ] == "no-store"


def test_scheduler_disabled(
    environment,
    monkeypatch,
):
    client, _, token, _ = environment

    monkeypatch.setenv(
        "NOTIFICATIONS_ENABLED", "false"
    )

    response = client.post(
        "/scheduler/claim",
        headers={
            "Authorization": f"Bearer {token}"
        },
    )

    assert response.status_code == 503


def test_scheduler_cannot_access_admin_analytics(
    environment
):
    client, _, token, _ = environment

    response = client.get(
        "/analytics/introductions",
        headers={
            "Authorization": f"Bearer {token}"
        },
    )

    assert response.status_code == 401


def test_scheduler_claim_and_acknowledge_api(
    environment
):
    client, factory, token, now = environment

    campaign = add_campaign(factory)

    add_resume(factory, now, campaign)

    headers = {
        "Authorization": f"Bearer {token}"
    }

    response = client.post(
        "/scheduler/claim",
        headers=headers,
    )

    assert response.status_code == 200

    delivery = response.json()["delivery"]

    assert set(delivery) == {
        "claim_id",
        "subject",
        "body",
    }

    assert str(campaign) not in delivery["body"]

    response = client.post(
        "/scheduler/acknowledge",
        headers=headers,
        json={
            "claim_id": delivery["claim_id"],
            "outcome": "sent",
        },
    )

    assert response.status_code == 200

    assert all(
        row.status == "sent"
        for row in rows(factory)
    )


def test_unknown_acknowledgement(environment):
    client, _, token, _ = environment

    response = client.post(
        "/scheduler/acknowledge",
        headers={
            "Authorization": f"Bearer {token}"
        },
        json={
            "claim_id": str(uuid4()),
            "outcome": "sent",
        },
    )

    assert response.status_code == 404


def test_scheduler_validation_redaction(
    environment
):
    client, _, token, _ = environment

    marker = "synthetic-private-marker"

    response = client.post(
        "/scheduler/acknowledge",
        headers={
            "Authorization": f"Bearer {token}"
        },
        json={
            "claim_id": marker,
            "outcome": "sent",
        },
    )

    assert response.status_code == 422

    assert response.json() == {
        "detail": "Invalid scheduler request"
    }

    assert marker not in response.text


@pytest.mark.parametrize(
    "route",
    [
        "/scheduler/claim",
        "/scheduler/acknowledge",
    ],
)
def test_scheduler_body_limit(
    environment, route
):
    client, _, token, _ = environment

    response = client.post(
        route,
        headers={
            "Authorization": f"Bearer {token}"
        },
        json={
            "oversized": "x" * 9000
        },
    )

    assert response.status_code == 413


def test_keyed_deduplication():
    first = secrets.token_urlsafe(32)
    second = secrets.token_urlsafe(32)

    identifier = uuid4()

    key = dedup_key(
        first, "introduction", identifier
    )

    assert len(key) == 64

    assert key == dedup_key(
        first, "introduction", identifier
    )

    assert key != dedup_key(
        second, "introduction", identifier
    )

    assert str(identifier) not in key



def test_concurrent_claims(environment):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    _, _, _, now = environment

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

    Factory = sessionmaker(
        bind=engine,
        expire_on_commit=False,
    )

    settings = read_notification_settings()

    session_id = uuid4()
    campaign_id = uuid4()

    member_key = dedup_key(
        settings.dedup_secret,
        "campaign_resume",
        session_id,
        campaign_id,
    )

    barrier = Barrier(2)

    try:
        with Factory.begin() as db:
            db.add(
                Campaign(
                    id=campaign_id,
                    public_token=(
                        "pp_" + secrets.token_urlsafe(32)
                    ),
                    company="Concurrent Claim QA",
                    role="ML Engineer",
                    channel="recruiter_outreach",
                )
            )

            db.flush()

            db.add(
                AnalyticsEvent(
                    session_id=session_id,
                    campaign_id=campaign_id,
                    event_type="resume_click",
                    event_target="resume",
                    page_path="/personal-portfolio-saee/",
                    created_at=now,
                )
            )

        def compete():
            with Factory() as db:
                db.execute(
                    text(
                        "SET LOCAL lock_timeout = '10s'"
                    )
                )

                pid = db.scalar(
                    text("SELECT pg_backend_pid()")
                )

                barrier.wait(timeout=10)

                result = claim_interactions(
                    db, settings, now
                )

                return pid, result

        with ThreadPoolExecutor(
            max_workers=2
        ) as executor:
            first = executor.submit(compete)
            second = executor.submit(compete)

            results = [
                first.result(timeout=30),
                second.result(timeout=30),
            ]

        assert results[0][0] != results[1][0]

        successful = [
            result
            for _, result in results
            if result is not None
        ]

        assert len(successful) == 1

        assert (
            "Concurrent Claim QA"
            in successful[0]["body"]
        )

        with Factory() as db:
            member = db.get(
                EmailDelivery, member_key
            )

            assert member is not None
            assert member.attempt_count == 1
            assert member.status == "claimed"

            batches = list(db.scalars(
                select(EmailDelivery).where(
                    EmailDelivery.claim_id
                    == member.claim_id,
                    EmailDelivery.delivery_type
                    == "interaction_batch",
                )
            ))

            assert len(batches) == 1

    finally:
        from sqlalchemy import delete

        with Factory.begin() as db:
            member = db.get(
                EmailDelivery, member_key
            )

            if member is not None:
                claim_id = member.claim_id

                if claim_id is not None:
                    db.execute(
                        delete(EmailDelivery).where(
                            EmailDelivery.claim_id
                            == claim_id
                        )
                    )

                else:
                    db.delete(member)

            db.execute(
                delete(AnalyticsEvent).where(
                    AnalyticsEvent.session_id
                    == session_id
                )
            )

            db.execute(
                delete(Campaign).where(
                    Campaign.id == campaign_id
                )
            )

        engine.dispose()


def test_notification_failure_does_not_block_ingestion(
    environment,
    monkeypatch,
):
    from sqlalchemy.exc import SQLAlchemyError
    from backend import notification_routes

    client, factory, token, _ = environment

    def fail_notification(*args, **kwargs):
        raise SQLAlchemyError(
            "Synthetic notification failure"
        )

    monkeypatch.setattr(
        notification_routes,
        "claim_interactions",
        fail_notification,
    )

    response = client.post(
        "/scheduler/claim",
        headers={
            "Authorization": f"Bearer {token}"
        },
    )

    assert response.status_code == 503

    session_id = uuid4()

    response = client.post(
        "/events",
        json={
            "session_id": str(session_id),
            "event_type": "page_view",
            "page_path": "/personal-portfolio-saee/",
        },
        headers={
            "Origin": "https://saeedesai.github.io"
        },
    )

    assert response.status_code == 201

    with factory() as db:
        event = db.scalar(
            select(AnalyticsEvent).where(
                AnalyticsEvent.session_id
                == session_id
            )
        )

        assert event is not None


def test_expired_delivery_records_cleaned(environment):
    _, factory, _, now = environment

    expired_key = secrets.token_hex(32)
    retained_key = secrets.token_hex(32)

    with factory() as db:
        for key, expires in [
            (
                expired_key,
                now - timedelta(days=1),
            ),
            (
                retained_key,
                now + timedelta(days=1),
            ),
        ]:
            db.add(
                EmailDelivery(
                    dedup_key=key,
                    delivery_type="campaign_resume",
                    status="sent",
                    created_at=(
                        now - timedelta(days=100)
                    ),
                    expires_at=expires,
                    attempt_count=1,
                )
            )

        db.commit()

    assert claim(factory, now) is None

    with factory() as db:
        assert db.get(
            EmailDelivery, expired_key
        ) is None

        assert db.get(
            EmailDelivery, retained_key
        ) is not None


def test_batch_size_bounded(environment):
    _, factory, _, now = environment

    campaign = add_campaign(factory)

    for _ in range(25):
        add_resume(factory, now, campaign)

    delivery = claim(factory, now)

    assert delivery is not None

    assert delivery["body"].count(
        "Campaign resume click:"
    ) == 20

    acknowledge(
        factory, delivery, "sent", now
    )

    second = claim(factory, now)

    assert second is not None

    assert second["body"].count(
        "Campaign resume click:"
    ) == 5


def test_no_visitor_identifiers_in_email(environment):
    _, factory, _, now = environment

    campaign = add_campaign(factory)

    session = add_resume(
        factory, now, campaign
    )

    delivery = claim(factory, now)

    assert str(session) not in delivery["body"]
    assert str(campaign) not in delivery["body"]
    assert delivery["claim_id"] not in delivery["body"]

    with factory() as db:
        campaign_row = db.get(
            Campaign, campaign
        )

        assert (
            campaign_row.public_token
            not in delivery["body"]
        )

"""Weekly delivery integration against isolated PostgreSQL."""

from datetime import datetime, timedelta, timezone
from uuid import UUID

import pytest

from backend.models import EmailDelivery
from backend.notification_config import (
    read_notification_settings,
)
from backend.notifications import (
    claim_interactions,
    daily_reservations,
    dedup_key,
    eligible_weekly_period,
)

from backend.tests.test_notifications import (
    environment,
    add_campaign,
    add_resume,
    acknowledge,
    rows,
)


# Monday December 7, 2026, 8 AM Central.
MONDAY = datetime(
    2026, 12, 7, 14,
    tzinfo=timezone.utc,
)

ACTIVATION = datetime(
    2026, 12, 1, 18,
    tzinfo=timezone.utc,
)


@pytest.fixture
def weekly_environment(
    environment,
    monkeypatch,
):
    monkeypatch.setenv(
        "WEEKLY_REPORTS_ENABLED", "true"
    )

    monkeypatch.setenv(
        "NOTIFICATIONS_START_AT",
        ACTIVATION.isoformat(),
    )

    return environment


def claim(factory, when):
    with factory() as db:
        return claim_interactions(
            db,
            read_notification_settings(),
            when,
        )


def reservations(factory, when):
    with factory() as db:
        return daily_reservations(db, when)


def test_weekly_disabled_by_flag(environment):
    _, factory, _, _ = environment

    assert claim(factory, MONDAY) is None
    assert rows(factory, "weekly_report") == []


def test_before_monday_eight_not_eligible(
    weekly_environment
):
    _, factory, _, _ = weekly_environment

    assert claim(
        factory,
        MONDAY - timedelta(seconds=1),
    ) is None


def test_monday_eight_eligible(
    weekly_environment
):
    _, factory, _, _ = weekly_environment

    delivery = claim(factory, MONDAY)

    assert delivery is not None

    assert delivery["subject"] == (
        "PortfolioPulse | Weekly report | "
        "2026-11-30 to 2026-12-06"
    )

    assert "Recorded sessions: 0" in delivery["body"]

    assert reservations(factory, MONDAY) == 0


def test_catchup_later_in_week(
    weekly_environment
):
    _, factory, _, _ = weekly_environment

    delivery = claim(
        factory,
        MONDAY + timedelta(days=4),
    )

    assert delivery is not None

    assert "2026-11-30 to 2026-12-06" in (
        delivery["subject"]
    )


def test_prior_period_excluded_by_activation(
    weekly_environment
):
    _, factory, _, _ = weekly_environment

    # Latest completed period ended November 30,
    # before the notification activation on December 1.
    assert claim(
        factory,
        ACTIVATION + timedelta(hours=1),
    ) is None


def test_latest_completed_period_only(
    weekly_environment
):
    _, factory, _, _ = weekly_environment

    later = MONDAY + timedelta(days=21)

    delivery = claim(factory, later)

    assert delivery is not None

    assert "2026-12-21 to 2026-12-27" in (
        delivery["subject"]
    )

    assert len(rows(factory, "weekly_report")) == 1


@pytest.mark.parametrize(
    "when",
    [
        datetime(
            2027, 3, 15, 13,
            tzinfo=timezone.utc,
        ),
        datetime(
            2027, 11, 8, 14,
            tzinfo=timezone.utc,
        ),
    ],
)
def test_monday_hour_respects_dst(
    weekly_environment,
    when,
):
    settings = read_notification_settings()

    assert eligible_weekly_period(
        settings,
        when - timedelta(seconds=1),
    ) is None

    assert eligible_weekly_period(
        settings,
        when,
    ) is not None


def test_weekly_sent_persistent_deduplication(
    weekly_environment
):
    _, factory, _, _ = weekly_environment

    delivery = claim(factory, MONDAY)

    assert acknowledge(
        factory,
        delivery,
        "sent",
        MONDAY,
    )

    assert claim(
        factory,
        MONDAY + timedelta(minutes=30),
    ) is None

    assert claim(
        factory,
        MONDAY + timedelta(days=6),
    ) is None

    weekly = rows(
        factory, "weekly_report"
    )

    assert len(weekly) == 1
    assert weekly[0].status == "sent"
    assert weekly[0].attempt_count == 1

    settings = read_notification_settings()

    assert weekly[0].dedup_key == dedup_key(
        settings.dedup_secret,
        "weekly_report",
        "2026-11-30",
    )


def test_next_week_has_independent_key(
    weekly_environment
):
    _, factory, _, _ = weekly_environment

    first = claim(factory, MONDAY)

    acknowledge(
        factory, first, "sent", MONDAY
    )

    second = claim(
        factory,
        MONDAY + timedelta(days=7),
    )

    assert second is not None

    assert first["claim_id"] != second["claim_id"]

    assert len(rows(factory, "weekly_report")) == 2


def test_weekly_active_claim_blocks_interaction(
    weekly_environment
):
    _, factory, _, _ = weekly_environment

    assert claim(factory, MONDAY) is not None

    campaign = add_campaign(factory)

    add_resume(
        factory, MONDAY, campaign
    )

    assert claim(
        factory,
        MONDAY + timedelta(minutes=1),
    ) is None


def test_weekly_priority_then_interactions(
    weekly_environment
):
    _, factory, _, _ = weekly_environment

    campaign = add_campaign(factory)

    add_resume(
        factory, MONDAY, campaign
    )

    first = claim(factory, MONDAY)

    assert "Weekly report" in first["subject"]

    acknowledge(
        factory, first, "sent", MONDAY
    )

    second = claim(
        factory,
        MONDAY + timedelta(minutes=1),
    )

    assert second["subject"] == (
        "PortfolioPulse | New engagement"
    )

    assert reservations(factory, MONDAY) == 1


def test_interaction_limit_does_not_block_weekly(
    weekly_environment
):
    _, factory, _, _ = weekly_environment

    settings = read_notification_settings()

    with factory() as db:
        for index in range(10):
            when = MONDAY - timedelta(minutes=index)

            db.add(
                EmailDelivery(
                    dedup_key=dedup_key(
                        settings.dedup_secret,
                        "synthetic_batch",
                        index,
                    ),
                    delivery_type="interaction_batch",
                    status="sent",
                    created_at=when,
                    claimed_at=when,
                    completed_at=when,
                    expires_at=when + timedelta(days=90),
                    attempt_count=1,
                )
            )

        db.commit()

    assert reservations(factory, MONDAY) == 10

    delivery = claim(factory, MONDAY)

    assert delivery is not None
    assert "Weekly report" in delivery["subject"]

    acknowledge(
        factory, delivery, "sent", MONDAY
    )

    assert reservations(factory, MONDAY) == 10

    campaign = add_campaign(factory)

    add_resume(
        factory, MONDAY, campaign
    )

    assert claim(
        factory,
        MONDAY + timedelta(minutes=1),
    ) is None


def test_weekly_retry_limit(
    weekly_environment
):
    _, factory, _, _ = weekly_environment

    claims = set()

    for index in range(3):
        when = MONDAY + timedelta(minutes=index)

        delivery = claim(factory, when)

        assert delivery is not None

        claims.add(delivery["claim_id"])

        assert acknowledge(
            factory,
            delivery,
            "pre_send_failure",
            when,
        )

    assert len(claims) == 3

    assert claim(
        factory,
        MONDAY + timedelta(minutes=4),
    ) is None

    weekly = rows(factory, "weekly_report")

    assert len(weekly) == 1
    assert weekly[0].status == "failed"
    assert weekly[0].attempt_count == 3


def test_weekly_ambiguous_not_retried(
    weekly_environment
):
    _, factory, _, _ = weekly_environment

    delivery = claim(factory, MONDAY)

    acknowledge(
        factory,
        delivery,
        "ambiguous",
        MONDAY,
    )

    assert claim(
        factory,
        MONDAY + timedelta(hours=1),
    ) is None

    assert rows(
        factory, "weekly_report"
    )[0].status == "ambiguous"


def test_weekly_expired_claim_not_retried(
    weekly_environment
):
    _, factory, _, _ = weekly_environment

    delivery = claim(factory, MONDAY)

    assert delivery is not None

    later = MONDAY + timedelta(minutes=16)

    assert claim(factory, later) is None

    assert rows(
        factory, "weekly_report"
    )[0].status == "ambiguous"

    assert acknowledge(
        factory,
        delivery,
        "pre_send_failure",
        later,
    )

    assert rows(
        factory, "weekly_report"
    )[0].status == "ambiguous"


def test_weekly_acknowledgement_idempotent(
    weekly_environment
):
    _, factory, _, _ = weekly_environment

    delivery = claim(factory, MONDAY)

    assert acknowledge(
        factory, delivery, "sent", MONDAY
    )

    assert acknowledge(
        factory,
        delivery,
        "pre_send_failure",
        MONDAY,
    )

    assert rows(
        factory, "weekly_report"
    )[0].status == "sent"


def test_weekly_retry_old_claim_cannot_change_new_claim(
    weekly_environment
):
    _, factory, _, _ = weekly_environment

    first = claim(factory, MONDAY)

    acknowledge(
        factory,
        first,
        "pre_send_failure",
        MONDAY,
    )

    later = MONDAY + timedelta(minutes=1)

    second = claim(factory, later)

    assert second["claim_id"] != first["claim_id"]

    assert not acknowledge(
        factory,
        first,
        "sent",
        later,
    )

    current = rows(
        factory, "weekly_report"
    )[0]

    assert current.status == "claimed"

    assert current.claim_id == UUID(
        second["claim_id"]
    )

    acknowledge(
        factory,
        second,
        "sent",
        later,
    )

    assert rows(
        factory, "weekly_report"
    )[0].status == "sent"


def test_weekly_scheduler_http_roundtrip(
    weekly_environment,
    monkeypatch,
):
    client, factory, token, _ = weekly_environment

    monkeypatch.setattr(
        "backend.notifications.utc_now",
        lambda: MONDAY,
    )

    headers = {
        "Authorization": f"Bearer {token}"
    }

    response = client.post(
        "/scheduler/claim",
        json={},
        headers=headers,
    )

    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "no-store"

    delivery = response.json()["delivery"]

    assert set(delivery) == {
        "claim_id", "subject", "body"
    }

    assert delivery["subject"].startswith(
        "PortfolioPulse | Weekly report | "
    )

    assert len(delivery["subject"]) <= 150
    assert len(delivery["body"]) <= 15000

    assert token not in delivery["body"]

    response = client.post(
        "/scheduler/acknowledge",
        json={
            "claim_id": delivery["claim_id"],
            "outcome": "sent",
        },
        headers=headers,
    )

    assert response.status_code == 200

    assert response.json() == {
        "status": "accepted"
    }

    second = client.post(
        "/scheduler/claim",
        json={},
        headers=headers,
    )

    assert second.status_code == 200

    assert second.json() == {
        "delivery": None
    }

    weekly = rows(factory, "weekly_report")

    assert len(weekly) == 1
    assert weekly[0].status == "sent"

    assert reservations(factory, MONDAY) == 0


def test_pending_interaction_blocks_weekly_claim(
    weekly_environment,
):
    _, factory, _, _ = weekly_environment

    before = MONDAY - timedelta(minutes=1)

    campaign = add_campaign(factory)

    add_resume(factory, before, campaign)

    interaction = claim(factory, before)

    assert interaction["subject"] == (
        "PortfolioPulse | New engagement"
    )

    assert claim(factory, MONDAY) is None

    acknowledge(
        factory,
        interaction,
        "sent",
        MONDAY,
    )

    weekly = claim(factory, MONDAY)

    assert "Weekly report" in weekly["subject"]


def test_unacknowledged_weekly_does_not_block_forever(
    weekly_environment,
):
    _, factory, _, _ = weekly_environment

    weekly = claim(factory, MONDAY)

    assert weekly is not None

    later = MONDAY + timedelta(minutes=16)

    campaign = add_campaign(factory)

    add_resume(factory, later, campaign)

    interaction = claim(factory, later)

    assert interaction["subject"] == (
        "PortfolioPulse | New engagement"
    )

    assert rows(
        factory, "weekly_report"
    )[0].status == "ambiguous"


def test_weekly_toggle_does_not_prevent_acknowledgement(
    weekly_environment,
    monkeypatch,
):
    _, factory, _, _ = weekly_environment

    delivery = claim(factory, MONDAY)

    assert delivery is not None

    monkeypatch.setenv(
        "WEEKLY_REPORTS_ENABLED", "false"
    )

    assert acknowledge(
        factory,
        delivery,
        "sent",
        MONDAY,
    )

    assert rows(
        factory, "weekly_report"
    )[0].status == "sent"


def test_future_activation_excludes_weekly_claim(
    weekly_environment,
    monkeypatch,
):
    _, factory, _, _ = weekly_environment

    monkeypatch.setenv(
        "NOTIFICATIONS_START_AT",
        (MONDAY + timedelta(hours=1)).isoformat(),
    )

    assert claim(factory, MONDAY) is None

    assert rows(factory, "weekly_report") == []

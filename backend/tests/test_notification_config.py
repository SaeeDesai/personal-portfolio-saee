import secrets

import pytest

from backend.notification_config import (
    INTERACTION_DAILY_LIMIT,
    POLL_INTERVAL_MINUTES,
    REPORT_TIMEZONE,
    read_notification_settings,
)


VARIABLES = (
    "NOTIFICATIONS_ENABLED",
    "NOTIFY_CAMPAIGN_RESUME",
    "NOTIFY_ORDINARY_RESUME",
    "NOTIFY_INTRODUCTIONS",
    "WEEKLY_REPORTS_ENABLED",
    "NOTIFICATION_SCHEDULER_TOKEN",
    "NOTIFICATION_DEDUP_SECRET",
    "NOTIFICATIONS_START_AT",
)


@pytest.fixture(autouse=True)
def clean_configuration(monkeypatch):
    for name in VARIABLES:
        monkeypatch.delenv(name, raising=False)


def configure_enabled(monkeypatch):
    token = secrets.token_urlsafe(32)
    dedup = secrets.token_urlsafe(32)

    monkeypatch.setenv(
        "NOTIFICATIONS_ENABLED", "true"
    )

    monkeypatch.setenv(
        "NOTIFICATION_SCHEDULER_TOKEN", token
    )

    monkeypatch.setenv(
        "NOTIFICATION_DEDUP_SECRET", dedup
    )

    monkeypatch.setenv(
        "NOTIFICATIONS_START_AT",
        "2026-12-01T18:00:00Z",
    )

    return token, dedup


def test_safe_defaults():
    settings = read_notification_settings()

    assert settings.enabled is False
    assert settings.campaign_resume is True
    assert settings.ordinary_resume is False
    assert settings.introductions is True
    assert settings.weekly_reports is False


def test_locked_operational_defaults():
    assert INTERACTION_DAILY_LIMIT == 10
    assert POLL_INTERVAL_MINUTES == 30

    assert (
        REPORT_TIMEZONE.key == "America/Chicago"
    )


def test_enabled_configuration(monkeypatch):
    token, dedup = configure_enabled(monkeypatch)

    settings = read_notification_settings()

    assert settings.enabled is True
    assert settings.start_at.tzinfo is not None

    assert settings.scheduler_token == token
    assert settings.dedup_secret == dedup


def test_secrets_not_in_repr(monkeypatch):
    token, dedup = configure_enabled(monkeypatch)

    rendered = repr(read_notification_settings())

    assert token not in rendered
    assert dedup not in rendered


@pytest.mark.parametrize(
    "variable",
    [
        "NOTIFICATION_SCHEDULER_TOKEN",
        "NOTIFICATION_DEDUP_SECRET",
    ],
)
def test_missing_credentials_rejected(
    monkeypatch, variable
):
    configure_enabled(monkeypatch)

    monkeypatch.delenv(variable)

    with pytest.raises(ValueError):
        read_notification_settings()


def test_independent_secrets_required(monkeypatch):
    token, _ = configure_enabled(monkeypatch)

    monkeypatch.setenv(
        "NOTIFICATION_DEDUP_SECRET", token
    )

    with pytest.raises(ValueError):
        read_notification_settings()


@pytest.mark.parametrize(
    "value",
    [
        "",
        "not-a-timestamp",
        "2026-12-01T18:00:00",
    ],
)
def test_activation_timestamp_required(
    monkeypatch, value
):
    configure_enabled(monkeypatch)

    monkeypatch.setenv(
        "NOTIFICATIONS_START_AT", value
    )

    with pytest.raises(ValueError):
        read_notification_settings()


def test_invalid_boolean_rejected(monkeypatch):
    monkeypatch.setenv(
        "NOTIFICATIONS_ENABLED", "maybe"
    )

    with pytest.raises(ValueError):
        read_notification_settings()


def test_ordinary_notifications_configurable(
    monkeypatch
):
    monkeypatch.setenv(
        "NOTIFY_ORDINARY_RESUME", "true"
    )

    assert (
        read_notification_settings().ordinary_resume
        is True
    )


def test_independent_report_configuration(
    monkeypatch
):
    monkeypatch.setenv(
        "WEEKLY_REPORTS_ENABLED", "true"
    )

    settings = read_notification_settings()

    assert settings.weekly_reports is True
    assert settings.enabled is False

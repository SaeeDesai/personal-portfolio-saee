"""Configuration for shared scheduled email delivery."""

import os
import re

from dataclasses import dataclass, field
from datetime import datetime
from zoneinfo import ZoneInfo


REPORT_TIMEZONE = ZoneInfo("America/Chicago")

INTERACTION_DAILY_LIMIT = 10

POLL_INTERVAL_MINUTES = 30

INTERACTION_LOOKBACK_MINUTES = 120

CLAIM_TIMEOUT_MINUTES = 15

MAX_DELIVERY_ATTEMPTS = 3

DELIVERY_RETENTION_DAYS = 90


def read_flag(name, default):
    value = os.getenv(name)

    if value is None:
        return default

    value = value.strip().lower()

    if value == "true":
        return True

    if value == "false":
        return False

    raise ValueError(
        f"{name} must be true or false"
    )


@dataclass(frozen=True)
class NotificationSettings:
    enabled: bool
    campaign_resume: bool
    ordinary_resume: bool
    introductions: bool
    weekly_reports: bool
    start_at: datetime | None

    scheduler_token: str = field(repr=False)
    dedup_secret: str = field(repr=False)


def read_notification_settings():
    enabled = read_flag(
        "NOTIFICATIONS_ENABLED", False
    )

    token = os.getenv(
        "NOTIFICATION_SCHEDULER_TOKEN", ""
    )

    dedup_secret = os.getenv(
        "NOTIFICATION_DEDUP_SECRET", ""
    )

    raw_start = os.getenv(
        "NOTIFICATIONS_START_AT", ""
    ).strip()

    start_at = None

    if raw_start:
        try:
            start_at = datetime.fromisoformat(
                raw_start.replace("Z", "+00:00")
            )

            if (
                start_at.tzinfo is None
                or start_at.utcoffset() is None
            ):
                raise ValueError()

        except ValueError:
            raise ValueError(
                "NOTIFICATIONS_START_AT requires "
                "a timezone-aware ISO timestamp"
            ) from None

    if enabled:
        if not re.fullmatch(
            r"[A-Za-z0-9_-]{43}", token
        ):
            raise ValueError(
                "Invalid scheduler credential configuration"
            )

        if not re.fullmatch(
            r"[A-Za-z0-9_-]{43}", dedup_secret
        ):
            raise ValueError(
                "Invalid deduplication secret configuration"
            )

        if token == dedup_secret:
            raise ValueError(
                "Scheduler and deduplication secrets "
                "must be independent"
            )

        if start_at is None:
            raise ValueError(
                "Notification activation timestamp required"
            )

    return NotificationSettings(
        enabled=enabled,
        campaign_resume=read_flag(
            "NOTIFY_CAMPAIGN_RESUME", True
        ),
        ordinary_resume=read_flag(
            "NOTIFY_ORDINARY_RESUME", False
        ),
        introductions=read_flag(
            "NOTIFY_INTRODUCTIONS", True
        ),
        weekly_reports=read_flag(
            "WEEKLY_REPORTS_ENABLED", False
        ),
        start_at=start_at,
        scheduler_token=token,
        dedup_secret=dedup_secret,
    )

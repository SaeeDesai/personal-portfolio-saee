"""Privacy-conscious scheduled notification delivery."""

import hashlib
import hmac

from datetime import (
    datetime,
    timedelta,
    timezone,
)
from uuid import uuid4

from sqlalchemy import (
    delete,
    func,
    select,
    text,
    update,
)

from backend.models import (
    AnalyticsEvent,
    Campaign,
    EmailDelivery,
    ProfessionalIntroduction,
)

from backend.notification_config import (
    CLAIM_TIMEOUT_MINUTES,
    DELIVERY_RETENTION_DAYS,
    INTERACTION_DAILY_LIMIT,
    INTERACTION_LOOKBACK_MINUTES,
    MAX_DELIVERY_ATTEMPTS,
    REPORT_TIMEZONE,
)


from backend.weekly_reports import (
    build_weekly_report,
    completed_week_windows,
    format_weekly_email,
)


# Dedicated application-level PostgreSQL advisory lock.
DELIVERY_LOCK = 728431906

MAX_CANDIDATES = 100
MAX_BATCH_ITEMS = 20

WEEKLY_REPORT_HOUR = 8

DASHBOARD_URL = (
    "https://portfoliopulse-rev3.onrender.com/dashboard"
)


def utc_now():
    return datetime.now(timezone.utc)


def dedup_key(secret, *parts):
    message = "|".join(
        str(part) for part in parts
    ).encode("utf-8")

    return hmac.new(
        secret.encode("utf-8"),
        message,
        hashlib.sha256,
    ).hexdigest()


def delivery_lock(db):
    db.execute(
        text(
            "SELECT pg_advisory_xact_lock(:key)"
        ),
        {"key": DELIVERY_LOCK},
    )


def day_bounds(now):
    local = now.astimezone(REPORT_TIMEZONE)

    start = local.replace(
        hour=0,
        minute=0,
        second=0,
        microsecond=0,
    )

    end = start + timedelta(days=1)

    return (
        start.astimezone(timezone.utc),
        end.astimezone(timezone.utc),
    )


def recover_expired_claims(db, now):
    cutoff = now - timedelta(
        minutes=CLAIM_TIMEOUT_MINUTES
    )

    db.execute(
        update(EmailDelivery)
        .where(
            EmailDelivery.status == "claimed",
            EmailDelivery.claimed_at <= cutoff,
        )
        .values(
            status="ambiguous",
            completed_at=now,
        )
    )


def cleanup_deliveries(db, now):
    db.execute(
        delete(EmailDelivery).where(
            EmailDelivery.expires_at <= now,
            EmailDelivery.status != "claimed",
        )
    )


def daily_reservations(db, now):
    start, end = day_bounds(now)

    return db.scalar(
        select(func.count())
        .select_from(EmailDelivery)
        .where(
            EmailDelivery.delivery_type
            == "interaction_batch",
            EmailDelivery.claimed_at >= start,
            EmailDelivery.claimed_at < end,
        )
    )


def select_candidates(db, settings, now):
    cutoff = max(
        settings.start_at,
        now - timedelta(
            minutes=INTERACTION_LOOKBACK_MINUTES
        ),
    )

    candidates = {}

    if settings.campaign_resume:
        rows = db.execute(
            select(
                AnalyticsEvent.session_id,
                AnalyticsEvent.campaign_id,
                Campaign.company,
                Campaign.role,
                func.min(
                    AnalyticsEvent.created_at
                ).label("recorded_at"),
            )
            .join(
                Campaign,
                Campaign.id
                == AnalyticsEvent.campaign_id,
            )
            .where(
                AnalyticsEvent.event_type
                == "resume_click",
                AnalyticsEvent.created_at >= cutoff,
                AnalyticsEvent.created_at <= now,
            )
            .group_by(
                AnalyticsEvent.session_id,
                AnalyticsEvent.campaign_id,
                Campaign.company,
                Campaign.role,
            )
            .order_by(
                func.min(
                    AnalyticsEvent.created_at
                ).desc(),
                AnalyticsEvent.session_id,
                AnalyticsEvent.campaign_id,
            )
            .limit(MAX_CANDIDATES)
        ).all()

        for row in rows:
            key = dedup_key(
                settings.dedup_secret,
                "campaign_resume",
                row.session_id,
                row.campaign_id,
            )

            candidates[key] = {
                "type": "campaign_resume",
                "recorded_at": row.recorded_at,
                "company": row.company,
                "role": row.role,
            }

    if settings.ordinary_resume:
        rows = db.execute(
            select(
                AnalyticsEvent.session_id,
                func.min(
                    AnalyticsEvent.created_at
                ).label("recorded_at"),
            )
            .where(
                AnalyticsEvent.event_type
                == "resume_click",
                AnalyticsEvent.campaign_id.is_(None),
                AnalyticsEvent.created_at >= cutoff,
                AnalyticsEvent.created_at <= now,
            )
            .group_by(AnalyticsEvent.session_id)
            .order_by(
                func.min(
                    AnalyticsEvent.created_at
                ).desc(),
                AnalyticsEvent.session_id,
            )
            .limit(MAX_CANDIDATES)
        ).all()

        for row in rows:
            key = dedup_key(
                settings.dedup_secret,
                "ordinary_resume",
                row.session_id,
            )

            candidates[key] = {
                "type": "ordinary_resume",
                "recorded_at": row.recorded_at,
            }

    if settings.introductions:
        # Select only internal IDs and timestamps.
        # Never retrieve organization details for email.
        rows = db.execute(
            select(
                ProfessionalIntroduction.id,
                ProfessionalIntroduction.created_at,
            )
            .where(
                ProfessionalIntroduction.created_at
                >= cutoff,
                ProfessionalIntroduction.created_at
                <= now,
                ProfessionalIntroduction.expires_at
                > now,
            )
            .order_by(
                ProfessionalIntroduction.created_at.desc(),
                ProfessionalIntroduction.id,
            )
            .limit(MAX_CANDIDATES)
        ).all()

        for row in rows:
            key = dedup_key(
                settings.dedup_secret,
                "introduction",
                row.id,
            )

            candidates[key] = {
                "type": "introduction",
                "recorded_at": row.created_at,
            }

    return candidates


def eligible_candidates(db, candidates):
    if not candidates:
        return []

    existing = {
        row.dedup_key: row
        for row in db.scalars(
            select(EmailDelivery).where(
                EmailDelivery.dedup_key.in_(
                    list(candidates)
                )
            )
        )
    }

    selected = []

    for key, item in candidates.items():
        previous = existing.get(key)

        if previous is None:
            selected.append((key, item, None))

        elif (
            previous.status == "pending"
            and previous.attempt_count
            < MAX_DELIVERY_ATTEMPTS
        ):
            selected.append(
                (key, item, previous)
            )

    priority = {
        "introduction": 0,
        "campaign_resume": 1,
        "ordinary_resume": 2,
    }

    selected.sort(
        key=lambda entry: (
            priority[entry[1]["type"]],
            entry[1]["recorded_at"],
            entry[0],
        )
    )

    return selected[:MAX_BATCH_ITEMS]


def safe_label(value):
    # Campaign labels are private administrator metadata.
    # Flatten control whitespace for plain-text emails.
    return " ".join(value.split())[:150]


def build_interaction_email(selected):
    lines = [
        "PortfolioPulse recorded the following activity:",
        "",
    ]

    introduction_count = 0
    ordinary_count = 0

    for _, item, _ in selected:
        kind = item["type"]

        if kind == "introduction":
            introduction_count += 1

        elif kind == "ordinary_resume":
            ordinary_count += 1

        elif kind == "campaign_resume":
            company = safe_label(item["company"])
            role = safe_label(item["role"])

            lines.append(
                f"- Campaign resume click: {company} / {role}"
            )

    if introduction_count:
        lines.append(
            "- New voluntary professional introductions: "
            f"{introduction_count}"
        )

    if ordinary_count:
        lines.append(
            "- Unattributed resume engagement: "
            f"{ordinary_count}"
        )

    lines.extend([
        "",
        "View your private dashboard:",
        DASHBOARD_URL,
        "",
        "Recorded interactions do not establish visitor "
        "identity, completed downloads or recruitment intent.",
        "",
        "Introduction details are available only in the "
        "authenticated dashboard and are self-reported "
        "and unverified.",
    ])

    return {
        "subject": "PortfolioPulse | New engagement",
        "body": "\n".join(lines),
    }


def eligible_weekly_period(settings, now):
    """Latest completed week, available Monday from 8 AM."""

    if not settings.weekly_reports:
        return None

    if settings.start_at is None:
        return None

    if now < settings.start_at:
        return None

    local = now.astimezone(REPORT_TIMEZONE)

    if (
        local.weekday() == 0
        and local.hour < WEEKLY_REPORT_HOUR
    ):
        return None

    period, _ = completed_week_windows(now)

    # Do not deliver reports for periods completed before
    # the notification system's activation.
    if period.end < settings.start_at:
        return None

    return period


def claim_weekly_report(db, settings, now):
    """Claim a weekly report while holding the delivery lock.

    The caller owns transaction recovery and locking.
    A successful claim is committed before returning.
    """

    period = eligible_weekly_period(settings, now)

    if period is None:
        return None

    key = dedup_key(
        settings.dedup_secret,
        "weekly_report",
        period.start_date.isoformat(),
    )

    previous = db.get(EmailDelivery, key)

    if previous is not None:
        if (
            previous.status != "pending"
            or previous.attempt_count
            >= MAX_DELIVERY_ATTEMPTS
        ):
            return None

    email = format_weekly_email(
        build_weekly_report(db, now)
    )

    claim_id = uuid4()

    if previous is None:
        row = EmailDelivery(
            dedup_key=key,
            delivery_type="weekly_report",
            status="claimed",
            claim_id=claim_id,
            created_at=now,
            claimed_at=now,
            expires_at=now + timedelta(
                days=DELIVERY_RETENTION_DAYS
            ),
            attempt_count=1,
        )

        db.add(row)

    else:
        previous.status = "claimed"
        previous.claim_id = claim_id
        previous.claimed_at = now
        previous.completed_at = None
        previous.attempt_count += 1

    db.commit()

    return {
        "claim_id": str(claim_id),
        "subject": email["subject"],
        "body": email["body"],
    }


def claim_interactions(db, settings, now=None):
    # Existing public scheduler entry point.
    # Weekly and interaction deliveries share its protocol.
    delivery_lock(db)

    now = now or utc_now()

    recover_expired_claims(db, now)
    cleanup_deliveries(db, now)

    # Only one unresolved email claim at a time, regardless
    # of delivery category.
    active = db.scalar(
        select(func.count())
        .select_from(EmailDelivery)
        .where(
            EmailDelivery.delivery_type.in_(
                ("interaction_batch", "weekly_report")
            ),
            EmailDelivery.status == "claimed",
        )
    )

    if active:
        db.commit()
        return None

    # Weekly delivery has an independent allowance.
    # Give a due weekly report priority for this poll.
    weekly = claim_weekly_report(db, settings, now)

    if weekly is not None:
        return weekly

    if daily_reservations(db, now) >= (
        INTERACTION_DAILY_LIMIT
    ):
        db.commit()
        return None

    candidates = select_candidates(
        db, settings, now
    )

    selected = eligible_candidates(
        db, candidates
    )

    if not selected:
        db.commit()
        return None

    claim_id = uuid4()

    expires_at = now + timedelta(
        days=DELIVERY_RETENTION_DAYS
    )

    batch = EmailDelivery(
        dedup_key=dedup_key(
            settings.dedup_secret,
            "interaction_batch",
            claim_id,
        ),
        delivery_type="interaction_batch",
        status="claimed",
        claim_id=claim_id,
        created_at=now,
        claimed_at=now,
        expires_at=expires_at,
        attempt_count=1,
    )

    db.add(batch)

    for key, item, previous in selected:
        if previous is None:
            db.add(
                EmailDelivery(
                    dedup_key=key,
                    delivery_type=item["type"],
                    status="claimed",
                    claim_id=claim_id,
                    created_at=now,
                    claimed_at=now,
                    expires_at=expires_at,
                    attempt_count=1,
                )
            )

        else:
            previous.status = "claimed"
            previous.claim_id = claim_id
            previous.claimed_at = now
            previous.completed_at = None
            previous.attempt_count += 1

    email = build_interaction_email(selected)

    db.commit()

    return {
        "claim_id": str(claim_id),
        "subject": email["subject"],
        "body": email["body"],
    }


def acknowledge_delivery(
    db, claim_id, outcome, now=None
):
    delivery_lock(db)

    now = now or utc_now()

    recover_expired_claims(db, now)

    batch = db.scalar(
        select(EmailDelivery).where(
            EmailDelivery.claim_id == claim_id,
            EmailDelivery.delivery_type.in_(
                ("interaction_batch", "weekly_report")
            ),
        )
    )

    if batch is None:
        db.commit()
        return False

    # Duplicate acknowledgements cannot reopen a claim.
    if batch.status != "claimed":
        db.commit()
        return True

    if batch.delivery_type == "weekly_report":
        if outcome == "sent":
            batch.status = "sent"

        elif outcome == "pre_send_failure":
            batch.status = (
                "pending"
                if batch.attempt_count < MAX_DELIVERY_ATTEMPTS
                else "failed"
            )

        else:
            batch.status = "ambiguous"

        batch.completed_at = now

        db.commit()

        return True

    members = db.scalars(
        select(EmailDelivery).where(
            EmailDelivery.claim_id == claim_id,
            EmailDelivery.delivery_type
            != "interaction_batch",
            EmailDelivery.status == "claimed",
        )
    ).all()

    if outcome == "sent":
        batch.status = "sent"

        for member in members:
            member.status = "sent"

    elif outcome == "pre_send_failure":
        batch.status = "failed"

        for member in members:
            if (
                member.attempt_count
                < MAX_DELIVERY_ATTEMPTS
            ):
                member.status = "pending"
                member.claim_id = None

            else:
                member.status = "failed"

    else:
        batch.status = "ambiguous"

        for member in members:
            member.status = "ambiguous"

    batch.completed_at = now

    for member in members:
        member.completed_at = now

    db.commit()

    return True

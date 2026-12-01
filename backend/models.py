import uuid
from datetime import datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    DateTime,
    Integer,
    String,
    CheckConstraint,
    ForeignKey,
    Index,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import UUID, ARRAY
from sqlalchemy.orm import Mapped, mapped_column

from backend.database import Base


class Campaign(Base):
    __tablename__ = "campaigns"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )

    public_token: Mapped[str] = mapped_column(
        String(46),
        nullable=False,
    )

    company: Mapped[str] = mapped_column(
        String(150),
        nullable=False,
    )

    role: Mapped[str] = mapped_column(
        String(150),
        nullable=False,
    )

    channel: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    archived_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    __table_args__ = (
        UniqueConstraint(
            "public_token",
            name="uq_campaigns_public_token",
        ),
    )


class AnalyticsEvent(Base):
    __tablename__ = "analytics_events"

    id: Mapped[int] = mapped_column(
        BigInteger, primary_key=True, autoincrement=True
    )

    session_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), nullable=False
    )

    campaign_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey(
            "campaigns.id",
            name="fk_events_campaign_id",
        ),
        nullable=True,
    )
    event_type: Mapped[str] = mapped_column(
        String(32), nullable=False
    )

    page_path: Mapped[str] = mapped_column(
        String(255), nullable=False
    )

    event_target: Mapped[str | None] = mapped_column(String(150))
    referrer_domain: Mapped[str | None] = mapped_column(String(253))

    utm_source: Mapped[str | None] = mapped_column(String(100))
    utm_medium: Mapped[str | None] = mapped_column(String(100))
    utm_campaign: Mapped[str | None] = mapped_column(String(150))

    device_type: Mapped[str | None] = mapped_column(String(10))
    country_code: Mapped[str | None] = mapped_column(String(2))

    scroll_depth: Mapped[int | None] = mapped_column(Integer)
    active_seconds: Mapped[int | None] = mapped_column(Integer)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    __table_args__ = (
        CheckConstraint(
            "scroll_depth BETWEEN 0 AND 100",
            name="ck_scroll_depth",
        ),
        CheckConstraint(
            "active_seconds >= 0",
            name="ck_active_seconds",
        ),
        CheckConstraint(
            "device_type IN ('desktop', 'mobile', 'tablet', 'unknown')",
            name="ck_device_type",
        ),
        Index("ix_events_created_at", "created_at"),
        Index("ix_events_session_id", "session_id"),
        Index("ix_events_type_created_at", "event_type", "created_at"),
        Index(
            "ix_events_campaign_created_at",
            "campaign_id",
            "created_at",
        ),
    )

class AdminSession(Base):
    __tablename__ = "admin_sessions"

    token_hash: Mapped[str] = mapped_column(
        String(64),
        primary_key=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        index=True,
    )

class LoginAttempt(Base):
    __tablename__ = "login_attempts"

    id: Mapped[int] = mapped_column(
        BigInteger,
        primary_key=True,
        autoincrement=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
        index=True,
    )

class ProfessionalIntroduction(Base):
    __tablename__ = "professional_introductions"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )

    organization: Mapped[str] = mapped_column(
        String(120), nullable=False
    )

    professional_role: Mapped[str | None] = mapped_column(
        String(32), nullable=True
    )

    organization_domain: Mapped[str | None] = mapped_column(
        String(253), nullable=True
    )

    consent_version: Mapped[str] = mapped_column(
        String(16), nullable=False
    )

    association_consented: Mapped[bool] = mapped_column(
        Boolean, nullable=False
    )

    associated_event_ids: Mapped[list[int]] = mapped_column(
        ARRAY(BigInteger), nullable=False
    )

    deletion_token_hash: Mapped[str] = mapped_column(
        String(64), nullable=False, unique=True
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )

    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, index=True
    )

    __table_args__ = (
        CheckConstraint(
            "expires_at > created_at",
            name="ck_introduction_expiration",
        ),
        CheckConstraint(
            "cardinality(associated_event_ids) <= 500",
            name="ck_introduction_event_limit",
        ),
        CheckConstraint(
            "association_consented OR "
            "cardinality(associated_event_ids) = 0",
            name="ck_introduction_association_consent",
        ),
    )


class EmailDelivery(Base):
    __tablename__ = "email_deliveries"

    dedup_key: Mapped[str] = mapped_column(
        String(64),
        primary_key=True,
    )

    delivery_type: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
    )

    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
    )

    claim_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        nullable=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    claimed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )

    attempt_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        server_default="0",
    )

    __table_args__ = (
        CheckConstraint(
            "delivery_type IN ("
            "'campaign_resume', 'ordinary_resume', "
            "'introduction', 'interaction_batch', "
            "'weekly_report')",
            name="ck_email_delivery_type",
        ),
        CheckConstraint(
            "status IN ("
            "'pending', 'claimed', 'sent', "
            "'failed', 'ambiguous', 'suppressed')",
            name="ck_email_delivery_status",
        ),
        CheckConstraint(
            "attempt_count >= 0",
            name="ck_email_delivery_attempt_count",
        ),
        CheckConstraint(
            "expires_at > created_at",
            name="ck_email_delivery_expiration",
        ),
        Index(
            "ix_email_deliveries_claim_id",
            "claim_id",
        ),
        Index(
            "ix_email_deliveries_type_claimed",
            "delivery_type",
            "claimed_at",
        ),
        Index(
            "ix_email_deliveries_expires_at",
            "expires_at",
        ),
    )

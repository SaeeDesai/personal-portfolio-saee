"""Add shared email delivery state.

Revision ID: a91e4c7b2d60
Revises: f3a82c19d604
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "a91e4c7b2d60"
down_revision = "f3a82c19d604"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "email_deliveries",
        sa.Column(
            "dedup_key",
            sa.String(64),
            nullable=False,
        ),
        sa.Column(
            "delivery_type",
            sa.String(20),
            nullable=False,
        ),
        sa.Column(
            "status",
            sa.String(20),
            nullable=False,
        ),
        sa.Column(
            "claim_id",
            postgresql.UUID(as_uuid=True),
            nullable=True,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "claimed_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
        sa.Column(
            "completed_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
        sa.Column(
            "expires_at",
            sa.DateTime(timezone=True),
            nullable=False,
        ),
        sa.Column(
            "attempt_count",
            sa.Integer(),
            server_default="0",
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("dedup_key"),
        sa.CheckConstraint(
            "delivery_type IN ("
            "'campaign_resume', 'ordinary_resume', "
            "'introduction', 'interaction_batch', "
            "'weekly_report')",
            name="ck_email_delivery_type",
        ),
        sa.CheckConstraint(
            "status IN ("
            "'pending', 'claimed', 'sent', "
            "'failed', 'ambiguous', 'suppressed')",
            name="ck_email_delivery_status",
        ),
        sa.CheckConstraint(
            "attempt_count >= 0",
            name="ck_email_delivery_attempt_count",
        ),
        sa.CheckConstraint(
            "expires_at > created_at",
            name="ck_email_delivery_expiration",
        ),
    )

    op.create_index(
        "ix_email_deliveries_claim_id",
        "email_deliveries",
        ["claim_id"],
    )

    op.create_index(
        "ix_email_deliveries_type_claimed",
        "email_deliveries",
        ["delivery_type", "claimed_at"],
    )

    op.create_index(
        "ix_email_deliveries_expires_at",
        "email_deliveries",
        ["expires_at"],
    )


def downgrade():
    op.drop_index(
        "ix_email_deliveries_expires_at",
        table_name="email_deliveries",
    )

    op.drop_index(
        "ix_email_deliveries_type_claimed",
        table_name="email_deliveries",
    )

    op.drop_index(
        "ix_email_deliveries_claim_id",
        table_name="email_deliveries",
    )

    op.drop_table("email_deliveries")

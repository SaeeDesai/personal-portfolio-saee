"""Add voluntary professional introductions.

Revision ID: f3a82c19d604
Revises: e8b4c2d91a60
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "f3a82c19d604"
down_revision = "e8b4c2d91a60"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "professional_introductions",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            nullable=False,
        ),
        sa.Column(
            "organization",
            sa.String(120),
            nullable=False,
        ),
        sa.Column(
            "professional_role",
            sa.String(32),
            nullable=True,
        ),
        sa.Column(
            "organization_domain",
            sa.String(253),
            nullable=True,
        ),
        sa.Column(
            "consent_version",
            sa.String(16),
            nullable=False,
        ),
        sa.Column(
            "association_consented",
            sa.Boolean(),
            nullable=False,
        ),
        sa.Column(
            "associated_event_ids",
            postgresql.ARRAY(sa.BigInteger()),
            nullable=False,
        ),
        sa.Column(
            "deletion_token_hash",
            sa.String(64),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
        ),
        sa.Column(
            "expires_at",
            sa.DateTime(timezone=True),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("deletion_token_hash"),
        sa.CheckConstraint(
            "expires_at > created_at",
            name="ck_introduction_expiration",
        ),
        sa.CheckConstraint(
            "cardinality(associated_event_ids) <= 500",
            name="ck_introduction_event_limit",
        ),
        sa.CheckConstraint(
            "association_consented OR "
            "cardinality(associated_event_ids) = 0",
            name="ck_introduction_association_consent",
        ),
    )

    op.create_index(
        "ix_professional_introductions_expires_at",
        "professional_introductions",
        ["expires_at"],
    )


def downgrade():
    op.drop_index(
        "ix_professional_introductions_expires_at",
        table_name="professional_introductions",
    )
    op.drop_table("professional_introductions")

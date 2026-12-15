"""Provider quota usage and response cache.

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-15 21:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "provider_usage",
        sa.Column("provider", sa.String(length=32), nullable=False),
        sa.Column("day", sa.String(length=10), nullable=False),
        sa.Column("units", sa.Integer(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint("units >= 0", name=op.f("ck_provider_usage_units_non_negative")),
        sa.PrimaryKeyConstraint("provider", "day", name=op.f("pk_provider_usage")),
    )
    op.create_table(
        "provider_cache",
        sa.Column("key", sa.String(length=64), nullable=False),
        sa.Column("provider", sa.String(length=32), nullable=False),
        sa.Column("response", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("expires_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("key", name=op.f("pk_provider_cache")),
    )
    with op.batch_alter_table("provider_cache", schema=None) as batch_op:
        batch_op.create_index(
            batch_op.f("ix_provider_cache_expires_at"), ["expires_at"], unique=False
        )


def downgrade() -> None:
    with op.batch_alter_table("provider_cache", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_provider_cache_expires_at"))
    op.drop_table("provider_cache")
    op.drop_table("provider_usage")

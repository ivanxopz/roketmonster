"""Add auditable channel synchronization runs.

Revision ID: 0004
Revises: 0003
Create Date: 2026-08-06
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "channel_sync_runs",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("channel_name", sa.String(length=80), nullable=False),
        sa.Column("operation", sa.String(length=40), nullable=False),
        sa.Column("status", sa.String(length=40), nullable=False),
        sa.Column("orders_found", sa.Integer(), nullable=False),
        sa.Column("new_count", sa.Integer(), nullable=False),
        sa.Column("existing_count", sa.Integer(), nullable=False),
        sa.Column("issue_count", sa.Integer(), nullable=False),
        sa.Column("message", sa.String(length=1000), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_channel_sync_runs_channel_name",
        "channel_sync_runs",
        ["channel_name"],
        unique=False,
    )
    op.create_index(
        "ix_channel_sync_runs_occurred_at",
        "channel_sync_runs",
        ["occurred_at"],
        unique=False,
    )
    op.create_index(
        "ix_channel_sync_runs_status",
        "channel_sync_runs",
        ["status"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_channel_sync_runs_status", table_name="channel_sync_runs")
    op.drop_index("ix_channel_sync_runs_occurred_at", table_name="channel_sync_runs")
    op.drop_index("ix_channel_sync_runs_channel_name", table_name="channel_sync_runs")
    op.drop_table("channel_sync_runs")

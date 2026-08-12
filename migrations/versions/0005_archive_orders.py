"""Add reversible operational order archiving.

Revision ID: 0005
Revises: 0004
Create Date: 2026-08-12
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("orders", sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True))
    op.create_index("ix_orders_archived_at", "orders", ["archived_at"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_orders_archived_at", table_name="orders")
    op.drop_column("orders", "archived_at")

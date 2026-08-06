"""Add auditable print jobs.

Revision ID: 0002
Revises: 0001
Create Date: 2026-08-06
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
        "print_jobs",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("source", sa.String(length=80), nullable=False),
        sa.Column("source_order_id", sa.String(length=160), nullable=False),
        sa.Column("store_id", sa.String(length=160), nullable=True),
        sa.Column("document_kind", sa.String(length=40), nullable=False),
        sa.Column("status", sa.String(length=40), nullable=False),
        sa.Column("file_path", sa.Text(), nullable=False),
        sa.Column("printer_name", sa.String(length=300), nullable=True),
        sa.Column("copies", sa.Integer(), nullable=False),
        sa.Column("error_message", sa.String(length=1000), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_print_jobs_created_at", "print_jobs", ["created_at"], unique=False)
    op.create_index(
        "ix_print_jobs_source_order_id",
        "print_jobs",
        ["source_order_id"],
        unique=False,
    )
    op.create_index("ix_print_jobs_status", "print_jobs", ["status"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_print_jobs_status", table_name="print_jobs")
    op.drop_index("ix_print_jobs_source_order_id", table_name="print_jobs")
    op.drop_index("ix_print_jobs_created_at", table_name="print_jobs")
    op.drop_table("print_jobs")

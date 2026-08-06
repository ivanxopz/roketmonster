"""Add email ingestion audit and managed document paths.

Revision ID: 0003
Revises: 0002
Create Date: 2026-08-06
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("order_documents", sa.Column("file_path", sa.Text(), nullable=True))
    op.create_table(
        "email_ingestions",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("fingerprint", sa.String(length=64), nullable=False),
        sa.Column("message_id", sa.String(length=500), nullable=True),
        sa.Column("subject", sa.String(length=1000), nullable=False),
        sa.Column("sender", sa.String(length=500), nullable=False),
        sa.Column("source", sa.String(length=80), nullable=False),
        sa.Column("source_order_id", sa.String(length=160), nullable=False),
        sa.Column("store_id", sa.String(length=160), nullable=False),
        sa.Column("attachment_count", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["source"], ["sales_sources.key"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_email_ingestions_created_at", "email_ingestions", ["created_at"], unique=False
    )
    op.create_index(
        "ix_email_ingestions_fingerprint", "email_ingestions", ["fingerprint"], unique=True
    )
    op.create_index(
        "ix_email_ingestions_source_order_id",
        "email_ingestions",
        ["source_order_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_email_ingestions_source_order_id", table_name="email_ingestions")
    op.drop_index("ix_email_ingestions_fingerprint", table_name="email_ingestions")
    op.drop_index("ix_email_ingestions_created_at", table_name="email_ingestions")
    op.drop_table("email_ingestions")
    op.drop_column("order_documents", "file_path")

"""Persistencia de auditoría de importaciones de correo."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, ForeignKeyConstraint, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from roketmonster.modules.orders.infrastructure.orm import Base, utc_now


class EmailIngestionRecord(Base):
    __tablename__ = "email_ingestions"
    __table_args__ = (ForeignKeyConstraint(["source"], ["sales_sources.key"]),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    fingerprint: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    message_id: Mapped[str | None] = mapped_column(String(500))
    subject: Mapped[str] = mapped_column(String(1000))
    sender: Mapped[str] = mapped_column(String(500))
    source: Mapped[str] = mapped_column(String(80))
    source_order_id: Mapped[str] = mapped_column(String(160), index=True)
    store_id: Mapped[str] = mapped_column(String(160), default="default")
    attachment_count: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, index=True
    )

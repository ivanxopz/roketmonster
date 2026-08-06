"""Mapeo relacional del historial de impresión."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from roketmonster.modules.orders.infrastructure.orm import Base, utc_now


class PrintJobRecord(Base):
    __tablename__ = "print_jobs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    source: Mapped[str] = mapped_column(String(80))
    source_order_id: Mapped[str] = mapped_column(String(160), index=True)
    store_id: Mapped[str | None] = mapped_column(String(160))
    document_kind: Mapped[str] = mapped_column(String(40))
    status: Mapped[str] = mapped_column(String(40), index=True)
    file_path: Mapped[str] = mapped_column(Text)
    printer_name: Mapped[str | None] = mapped_column(String(300))
    copies: Mapped[int] = mapped_column(Integer, default=1)
    error_message: Mapped[str | None] = mapped_column(String(1000))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, index=True
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now
    )

"""Modelos canónicos del módulo de impresión."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from pathlib import Path

from pydantic import BaseModel, Field

from roketmonster.modules.orders.application.services import OrderReference


class DocumentKind(StrEnum):
    ORDER_SHEET = "order_sheet"
    PICKING_LIST = "picking_list"
    DISPATCH_LIST = "dispatch_list"
    EXTERNAL_PDF = "external_pdf"


class PrintJobStatus(StrEnum):
    PREVIEWED = "previewed"
    EXPORTED = "exported"
    PRINTED = "printed"
    FAILED = "failed"


class DocumentPreview(BaseModel):
    job_id: int
    reference: OrderReference
    kind: DocumentKind
    path: Path


class PrintJob(BaseModel):
    id: int | None = None
    reference: OrderReference
    document_kind: DocumentKind
    status: PrintJobStatus
    file_path: str
    printer_name: str | None = None
    copies: int = Field(default=1, ge=1, le=10)
    error_message: str | None = Field(default=None, max_length=1000)
    created_at: datetime
    updated_at: datetime

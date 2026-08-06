"""Modelos seguros para previsualizar y auditar correos importados."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from pydantic import BaseModel, Field

from roketmonster.modules.orders.application.services import OrderReference
from roketmonster.modules.orders.domain.models import DocumentType, OrderItem


class EmailAttachmentPreview(BaseModel):
    file_name: str
    content_type: str
    size: int = Field(ge=0)
    digest: str
    document_type: DocumentType
    valid: bool
    error: str | None = None


class EmailPreview(BaseModel):
    source_path: Path
    fingerprint: str
    message_id: str | None = None
    subject: str
    sender: str
    received_at: datetime
    order_id_candidate: str | None = None
    customer_name: str | None = None
    customer_email: str | None = None
    customer_phone: str | None = None
    items: list[OrderItem] = Field(default_factory=list)
    attachments: list[EmailAttachmentPreview] = Field(default_factory=list)
    ignored_attachments: list[str] = Field(default_factory=list)
    matched_reference: OrderReference | None = None
    issues: list[str] = Field(default_factory=list)
    already_imported: bool = False

    @property
    def can_commit(self) -> bool:
        has_target = self.matched_reference is not None or (
            self.order_id_candidate is not None and bool(self.items)
        )
        return has_target and not self.issues and not self.already_imported


class EmailIngestion(BaseModel):
    id: int | None = None
    fingerprint: str = Field(min_length=64, max_length=64)
    message_id: str | None = Field(default=None, max_length=500)
    subject: str = Field(max_length=1000)
    sender: str = Field(max_length=500)
    reference: OrderReference
    attachment_count: int = Field(ge=0)
    created_at: datetime

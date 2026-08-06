"""Entidades canónicas independientes del origen y la persistencia."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from enum import StrEnum

from pydantic import BaseModel, Field, field_validator


class OrderStatus(StrEnum):
    DRAFT = "draft"
    PENDING_REVIEW = "pending_review"
    CONFIRMED = "confirmed"
    PREPARING = "preparing"
    READY = "ready"
    SHIPPED = "shipped"
    DELIVERED = "delivered"
    CANCELLED = "cancelled"


class DocumentType(StrEnum):
    RECEIPT = "receipt"
    INVOICE = "invoice"
    PAYMENT_PROOF = "payment_proof"
    SHIPPING_LABEL = "shipping_label"
    PURCHASE_ORDER = "purchase_order"
    OTHER = "other"


class Customer(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    email: str | None = Field(default=None, max_length=320)
    phone: str | None = Field(default=None, max_length=50)


class OrderItem(BaseModel):
    external_id: str | None = None
    sku: str | None = Field(default=None, max_length=120)
    name: str = Field(min_length=1, max_length=300)
    variant: str | None = Field(default=None, max_length=300)
    quantity: int = Field(gt=0)
    unit_price: Decimal = Field(ge=0)
    total: Decimal = Field(ge=0)


class OrderDocument(BaseModel):
    document_type: DocumentType
    external_id: str | None = None
    file_name: str | None = None
    download_url: str | None = None
    file_path: str | None = Field(default=None, max_length=1000)


class OrderEvent(BaseModel):
    event_type: str = Field(min_length=1, max_length=80)
    occurred_at: datetime
    previous_status: OrderStatus | None = None
    new_status: OrderStatus | None = None
    message: str | None = Field(default=None, max_length=1000)


class SalesOrder(BaseModel):
    source: str = Field(min_length=1, max_length=80)
    source_order_id: str = Field(min_length=1, max_length=160)
    store_id: str | None = Field(default=None, max_length=160)
    status: OrderStatus = OrderStatus.PENDING_REVIEW
    placed_at: datetime
    customer: Customer
    items: list[OrderItem] = Field(min_length=1)
    currency: str = Field(default="CLP", min_length=3, max_length=3)
    subtotal: Decimal = Field(ge=0)
    shipping_total: Decimal = Field(default=Decimal("0"), ge=0)
    discount_total: Decimal = Field(default=Decimal("0"), ge=0)
    grand_total: Decimal = Field(ge=0)
    documents: list[OrderDocument] = Field(default_factory=list)
    notes: str | None = Field(default=None, max_length=4000)

    @field_validator("source")
    @classmethod
    def normalize_source(cls, value: str) -> str:
        return value.strip().lower().replace(" ", "-")

    @field_validator("currency")
    @classmethod
    def normalize_currency(cls, value: str) -> str:
        return value.upper()

    @property
    def deduplication_key(self) -> str:
        store = self.store_id or "default"
        return f"{self.source}:{store}:{self.source_order_id}"

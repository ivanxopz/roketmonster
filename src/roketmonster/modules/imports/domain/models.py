"""Modelos independientes para previsualizar y validar importaciones."""

from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, Field

from roketmonster.modules.orders.domain.models import SalesOrder


class ImportField(StrEnum):
    ORDER_ID = "order_id"
    PLACED_AT = "placed_at"
    CUSTOMER_NAME = "customer_name"
    CUSTOMER_EMAIL = "customer_email"
    CUSTOMER_PHONE = "customer_phone"
    PRODUCT_NAME = "product_name"
    SKU = "sku"
    QUANTITY = "quantity"
    UNIT_PRICE = "unit_price"
    LINE_TOTAL = "line_total"
    CURRENCY = "currency"
    STATUS = "status"
    STORE_ID = "store_id"
    NOTES = "notes"


class ImportIssue(BaseModel):
    row_number: int | None = Field(default=None, ge=2)
    field: ImportField | None = None
    message: str


class ImportPreview(BaseModel):
    file_name: str
    headers: list[str]
    row_count: int
    sample_rows: list[dict[str, str | int | float | None]]
    suggested_mapping: dict[ImportField, str]


class ImportValidation(BaseModel):
    source_rows: int
    orders: list[SalesOrder]
    issues: list[ImportIssue]
    existing_order_ids: list[str] = Field(default_factory=list)

    @property
    def is_valid(self) -> bool:
        return not self.issues and bool(self.orders)

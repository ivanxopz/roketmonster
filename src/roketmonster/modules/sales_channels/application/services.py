"""Previsualización y confirmación común para canales de venta."""

from __future__ import annotations

import asyncio

from pydantic import BaseModel, Field

from roketmonster.modules.orders.application.repositories import OrderRepository
from roketmonster.modules.orders.domain.models import SalesOrder
from roketmonster.modules.sales_channels.application.ports import (
    ChannelIssue,
    ConnectionCheck,
    SalesChannelAdapter,
)


class ChannelConfirmationRequired(RuntimeError):
    """La sincronización requiere confirmación humana."""


class ChannelPreview(BaseModel):
    channel_name: str
    orders: list[SalesOrder] = Field(default_factory=list)
    existing_order_ids: list[str] = Field(default_factory=list)
    issues: list[ChannelIssue] = Field(default_factory=list)
    next_cursor: str | None = None

    @property
    def can_commit(self) -> bool:
        return bool(self.orders)


class SalesChannelSyncService:
    def __init__(self, adapter: SalesChannelAdapter, repository: OrderRepository):
        self._adapter = adapter
        self._repository = repository

    @property
    def channel_name(self) -> str:
        return self._adapter.channel_name

    def test_connection(self) -> ConnectionCheck:
        return asyncio.run(self._adapter.test_connection())

    def preview(self, *, cursor: str | None = None) -> ChannelPreview:
        page = asyncio.run(self._adapter.fetch_orders(cursor=cursor))
        existing = [
            order.source_order_id
            for order in page.orders
            if self._repository.get(
                source=order.source,
                source_order_id=order.source_order_id,
                store_id=order.store_id,
            )
            is not None
        ]
        return ChannelPreview(
            channel_name=self._adapter.channel_name,
            orders=page.orders,
            existing_order_ids=existing,
            issues=page.issues,
            next_cursor=page.next_cursor,
        )

    def commit(self, preview: ChannelPreview, *, confirmed: bool = False) -> list[int]:
        if not confirmed:
            raise ChannelConfirmationRequired("Confirme los pedidos antes de importarlos.")
        if not preview.orders:
            raise ValueError("No existen pedidos válidos para importar.")
        return self._repository.save_many(preview.orders)

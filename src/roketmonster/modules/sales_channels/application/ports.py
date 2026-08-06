"""Puertos que aíslan el núcleo de APIs y formatos externos."""

from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import datetime

from pydantic import BaseModel, Field

from roketmonster.modules.orders.domain.models import OrderDocument, SalesOrder


class ConnectionCheck(BaseModel):
    connected: bool
    message: str


class ChannelIssue(BaseModel):
    source_order_id: str | None = None
    message: str


class OrderPage(BaseModel):
    orders: list[SalesOrder] = Field(default_factory=list)
    next_cursor: str | None = None
    issues: list[ChannelIssue] = Field(default_factory=list)


class SalesChannelAdapter(ABC):
    """Contrato mínimo para cualquier tienda o marketplace."""

    @property
    @abstractmethod
    def channel_name(self) -> str:
        """Identificador estable, por ejemplo ``shopify``."""

    @abstractmethod
    async def test_connection(self) -> ConnectionCheck:
        """Comprueba acceso sin modificar información remota."""

    @abstractmethod
    async def fetch_orders(
        self,
        *,
        updated_since: datetime | None = None,
        cursor: str | None = None,
    ) -> OrderPage:
        """Entrega pedidos normalizados y paginados."""

    @abstractmethod
    async def fetch_order(self, source_order_id: str) -> SalesOrder | None:
        """Obtiene el estado actual de un pedido."""

    async def fetch_documents(self, source_order_id: str) -> list[OrderDocument]:
        """Entrega documentos disponibles cuando el canal lo permite."""

        return []

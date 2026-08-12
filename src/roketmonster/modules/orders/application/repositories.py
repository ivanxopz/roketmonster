"""Puertos de persistencia del módulo de pedidos."""

from __future__ import annotations

import builtins
from abc import ABC, abstractmethod
from datetime import datetime
from pathlib import Path

from roketmonster.modules.orders.domain.models import OrderEvent, OrderStatus, SalesOrder


class OrderRepository(ABC):
    """Contrato independiente de SQLAlchemy, SQLite o servicios externos."""

    @abstractmethod
    def save(self, order: SalesOrder) -> int:
        """Crea o actualiza idempotentemente un pedido y devuelve su ID interno."""

    @abstractmethod
    def save_many(self, orders: list[SalesOrder]) -> list[int]:
        """Guarda un lote completo en una única transacción."""

    @abstractmethod
    def existing_order_ids(self, orders: list[SalesOrder]) -> list[str]:
        """Devuelve las identidades ya guardadas sin consultar pedido por pedido."""

    @abstractmethod
    def get(
        self,
        *,
        source: str,
        source_order_id: str,
        store_id: str | None = None,
    ) -> SalesOrder | None:
        """Busca un pedido por su identidad externa estable."""

    @abstractmethod
    def list(self, *, limit: int = 100, offset: int = 0) -> list[SalesOrder]:
        """Lista pedidos en orden descendente de fecha."""

    @abstractmethod
    def search(
        self,
        *,
        query: str = "",
        status: OrderStatus | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> builtins.list[SalesOrder]:
        """Busca pedidos por identidad, cliente o producto y filtra su estado."""

    @abstractmethod
    def count_by_status(self) -> dict[OrderStatus, int]:
        """Cuenta pedidos por estado para indicadores operativos."""

    @abstractmethod
    def archive_many(self, orders: list[SalesOrder], *, archived_at: datetime) -> int:
        """Saca pedidos de la operación activa conservando su trazabilidad."""

    @abstractmethod
    def update_status(
        self,
        *,
        source: str,
        source_order_id: str,
        status: OrderStatus,
        store_id: str | None = None,
        message: str | None = None,
    ) -> bool:
        """Actualiza el estado y registra el cambio cuando corresponde."""

    @abstractmethod
    def history(
        self,
        *,
        source: str,
        source_order_id: str,
        store_id: str | None = None,
    ) -> builtins.list[OrderEvent]:
        """Devuelve la trazabilidad cronológica del pedido."""


class OrderArchiveWriter(ABC):
    """Puerto para respaldar un lote antes de archivarlo en la operación."""

    @abstractmethod
    def write(
        self,
        orders: list[SalesOrder],
        *,
        archived_at: datetime,
        directory: Path,
    ) -> Path:
        """Escribe un respaldo verificable y devuelve su ruta final."""

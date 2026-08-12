"""Casos de uso para la operación diaria y trazable de pedidos."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from roketmonster.modules.orders.application.repositories import (
    OrderArchiveWriter,
    OrderRepository,
)
from roketmonster.modules.orders.domain.models import (
    Customer,
    OrderEvent,
    OrderStatus,
    SalesOrder,
)


class OrderChangeConfirmationRequired(RuntimeError):
    """Un cambio operativo necesita confirmación explícita."""


class OrderNotFoundError(LookupError):
    """La identidad externa no corresponde a un pedido registrado."""


class OrderArchiveConfirmationRequired(RuntimeError):
    """El retiro masivo requiere una confirmación explícita."""


@dataclass(frozen=True)
class OrderReference:
    source: str
    source_order_id: str
    store_id: str | None = None


@dataclass(frozen=True)
class OrderMetrics:
    total: int
    by_status: dict[OrderStatus, int]


@dataclass(frozen=True)
class OrderArchiveResult:
    path: Path
    order_count: int
    oldest_order_at: datetime
    archived_at: datetime


class OrderArchivingService:
    def __init__(
        self,
        repository: OrderRepository,
        writer: OrderArchiveWriter,
        directory: Path,
    ):
        self._repository = repository
        self._writer = writer
        self._directory = directory

    @property
    def archive_directory(self) -> Path:
        """Carpeta raíz donde se organizan los respaldos por año y mes."""
        return self._directory

    def ensure_archive_directory(self) -> Path:
        """Crea la carpeta operativa si aún no existe y devuelve su ruta."""
        self._directory.mkdir(parents=True, exist_ok=True)
        return self._directory

    def archive(
        self,
        orders: list[SalesOrder],
        *,
        confirmed: bool = False,
        archived_at: datetime | None = None,
    ) -> OrderArchiveResult:
        if not confirmed:
            raise OrderArchiveConfirmationRequired("Confirme el retiro masivo de pedidos.")
        unique_orders = list({order.deduplication_key: order for order in orders}.values())
        if not unique_orders:
            raise ValueError("No hay pedidos visibles para archivar.")
        timestamp = archived_at or datetime.now(UTC)
        oldest = min(order.placed_at for order in unique_orders)
        path = self._writer.write(
            unique_orders,
            archived_at=timestamp,
            directory=self._directory,
        )
        archived_count = self._repository.archive_many(unique_orders, archived_at=timestamp)
        return OrderArchiveResult(
            path=path,
            order_count=archived_count,
            oldest_order_at=oldest,
            archived_at=timestamp,
        )


class OrderManagementService:
    def __init__(self, repository: OrderRepository):
        self._repository = repository

    def search(
        self,
        *,
        query: str = "",
        status: OrderStatus | None = None,
        limit: int = 1000,
    ) -> list[SalesOrder]:
        return self._repository.search(query=query, status=status, limit=limit)

    def metrics(self) -> OrderMetrics:
        counts = self._repository.count_by_status()
        return OrderMetrics(total=sum(counts.values()), by_status=counts)

    def get(self, reference: OrderReference) -> SalesOrder:
        order = self._repository.get(
            source=reference.source,
            source_order_id=reference.source_order_id,
            store_id=reference.store_id,
        )
        if order is None:
            raise OrderNotFoundError("El pedido ya no existe.")
        return order

    def history(self, reference: OrderReference) -> list[OrderEvent]:
        return self._repository.history(
            source=reference.source,
            source_order_id=reference.source_order_id,
            store_id=reference.store_id,
        )

    def change_status(
        self,
        reference: OrderReference,
        status: OrderStatus,
        *,
        confirmed: bool = False,
        message: str | None = None,
    ) -> None:
        if not confirmed:
            raise OrderChangeConfirmationRequired("Confirme el cambio de estado.")
        updated = self._repository.update_status(
            source=reference.source,
            source_order_id=reference.source_order_id,
            store_id=reference.store_id,
            status=status,
            message=message or "Estado actualizado desde la ficha del pedido.",
        )
        if not updated:
            raise OrderNotFoundError("El pedido ya no existe.")

    def update_details(
        self,
        reference: OrderReference,
        *,
        customer_name: str,
        customer_email: str | None,
        customer_phone: str | None,
        notes: str | None,
        confirmed: bool = False,
    ) -> None:
        if not confirmed:
            raise OrderChangeConfirmationRequired("Confirme la edición del pedido.")
        order = self.get(reference)
        customer = Customer(
            name=customer_name,
            email=customer_email,
            phone=customer_phone,
        )
        updated = order.model_copy(update={"customer": customer, "notes": notes})
        self._repository.save(updated)

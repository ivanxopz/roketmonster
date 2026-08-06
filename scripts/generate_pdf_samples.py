"""Genera ejemplos públicos ficticios de los documentos de ROKETMONSTER."""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

from roketmonster.modules.orders.domain.models import (
    Customer,
    OrderItem,
    OrderStatus,
    SalesOrder,
)
from roketmonster.modules.printing.domain.models import DocumentKind
from roketmonster.modules.printing.infrastructure.pdf_renderer import ReportLabOrderRenderer


def sample_order() -> SalesOrder:
    items = [
        OrderItem(
            sku=f"SKU-{index:03}",
            name=f"Producto personalizado de demostración {index}",
            quantity=(index % 4) + 1,
            unit_price=Decimal("2500"),
            total=Decimal("2500") * ((index % 4) + 1),
        )
        for index in range(1, 7)
    ]
    subtotal = sum((item.total for item in items), start=Decimal("0"))
    return SalesOrder(
        source="tienda-demo",
        source_order_id="DEMO-2026-001",
        store_id="Sucursal Central",
        status=OrderStatus.PREPARING,
        placed_at=datetime(2026, 8, 6, 15, 30, tzinfo=UTC),
        customer=Customer(
            name="Cliente de demostración",
            email="cliente@example.com",
            phone="+56 9 1234 5678",
        ),
        items=items,
        currency="CLP",
        subtotal=subtotal,
        shipping_total=Decimal("3500"),
        grand_total=subtotal + Decimal("3500"),
        notes=(
            "Pedido ficticio para demostrar el formato. Verificar cantidades "
            "y embalaje antes del despacho."
        ),
    )


def main() -> None:
    output_directory = Path(__file__).resolve().parents[1] / "output" / "pdf"
    renderer = ReportLabOrderRenderer()
    order = sample_order()
    for kind in (
        DocumentKind.ORDER_SHEET,
        DocumentKind.PICKING_LIST,
        DocumentKind.DISPATCH_LIST,
    ):
        renderer.render(
            order,
            kind,
            output_directory / f"roketmonster-{kind.value}-sample.pdf",
        )


if __name__ == "__main__":
    main()

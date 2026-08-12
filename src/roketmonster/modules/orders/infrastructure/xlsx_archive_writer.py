"""Respaldo XLSX legible y seguro para pedidos retirados del panel."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.table import Table, TableStyleInfo

from roketmonster.modules.orders.application.repositories import OrderArchiveWriter
from roketmonster.modules.orders.domain.models import OrderStatus, SalesOrder

STATUS_LABELS = {
    OrderStatus.DRAFT: "Borrador",
    OrderStatus.PENDING_REVIEW: "Pendiente",
    OrderStatus.CONFIRMED: "Confirmado",
    OrderStatus.PREPARING: "Preparando",
    OrderStatus.READY: "Listo",
    OrderStatus.SHIPPED: "Enviado",
    OrderStatus.DELIVERED: "Entregado",
    OrderStatus.CANCELLED: "Cancelado",
}

DETAIL_HEADERS = (
    "Pedido",
    "Fecha del pedido",
    "Cliente",
    "Correo",
    "Teléfono",
    "Producto",
    "Variante",
    "SKU",
    "Cantidad",
    "Precio unitario",
    "Total de línea",
    "Moneda",
    "Subtotal pedido",
    "Envío",
    "Descuento",
    "Total pedido",
    "Estado",
    "Canal",
    "Tienda",
    "Notas",
    "Pedido más antiguo del lote",
    "Retirado de la visual",
)


def _local_naive(value: datetime) -> datetime:
    return value.astimezone().replace(tzinfo=None) if value.tzinfo else value


def _safe_text(value: str | None) -> str:
    text = value or ""
    return f"'{text}" if text.startswith(("=", "+", "-", "@")) else text


class XlsxOrderArchiveWriter(OrderArchiveWriter):
    def write(
        self,
        orders: list[SalesOrder],
        *,
        archived_at: datetime,
        directory: Path,
    ) -> Path:
        if not orders:
            raise ValueError("No se puede crear un respaldo vacío.")
        archived_local = _local_naive(archived_at)
        oldest = min(_local_naive(order.placed_at) for order in orders)
        target_directory = directory / f"{archived_local:%Y}" / f"{archived_local:%m}"
        target_directory.mkdir(parents=True, exist_ok=True)
        base_name = (
            f"pedidos_archivados_desde_{oldest:%Y-%m-%d}_"
            f"retirados_{archived_local:%Y-%m-%d_%H%M%S}"
        )
        path = self._unique_path(target_directory, base_name)

        workbook = Workbook()
        details = workbook.active
        details.title = "Pedidos archivados"
        details.append(DETAIL_HEADERS)
        for order in orders:
            for item in order.items:
                details.append(
                    (
                        _safe_text(order.source_order_id),
                        _local_naive(order.placed_at),
                        _safe_text(order.customer.name),
                        _safe_text(order.customer.email),
                        _safe_text(order.customer.phone),
                        _safe_text(item.name),
                        _safe_text(item.variant),
                        _safe_text(item.sku),
                        item.quantity,
                        item.unit_price,
                        item.total,
                        order.currency,
                        order.subtotal,
                        order.shipping_total,
                        order.discount_total,
                        order.grand_total,
                        STATUS_LABELS[order.status],
                        _safe_text(order.source),
                        _safe_text(order.store_id),
                        _safe_text(order.notes),
                        oldest,
                        archived_local,
                    )
                )
        self._format_details(details)

        summary = workbook.create_sheet("Resumen")
        summary_rows: tuple[tuple[str, Any], ...] = (
            ("Pedidos retirados", len(orders)),
            ("Unidades totales", sum(item.quantity for order in orders for item in order.items)),
            ("Fecha del pedido más antiguo", oldest),
            ("Fecha y hora de retiro", archived_local),
            ("Carpeta de respaldo", str(target_directory)),
            ("Observación", "Los pedidos permanecen archivados en la base local."),
        )
        for label, value in summary_rows:
            summary.append((label, value))
        summary.column_dimensions["A"].width = 34
        summary.column_dimensions["B"].width = 72
        for cell in summary["A"]:
            cell.font = Font(bold=True, color="4D3BD0")
        summary["B3"].number_format = "dd/mm/yyyy hh:mm"
        summary["B4"].number_format = "dd/mm/yyyy hh:mm"

        workbook.properties.title = "Archivo operativo de pedidos ROKETMONSTER"
        workbook.properties.subject = "Pedidos retirados de la visual operativa"
        workbook.save(path)
        return path

    @staticmethod
    def _unique_path(directory: Path, base_name: str) -> Path:
        candidate = directory / f"{base_name}.xlsx"
        suffix = 2
        while candidate.exists():
            candidate = directory / f"{base_name}_{suffix}.xlsx"
            suffix += 1
        return candidate

    @staticmethod
    def _format_details(sheet: Any) -> None:
        header_fill = PatternFill("solid", fgColor="6C55F7")
        for cell in sheet[1]:
            cell.fill = header_fill
            cell.font = Font(color="FFFFFF", bold=True)
            cell.alignment = Alignment(horizontal="center")
        sheet.freeze_panes = "A2"
        sheet.auto_filter.ref = sheet.dimensions
        table = Table(displayName="PedidosArchivados", ref=sheet.dimensions)
        table.tableStyleInfo = TableStyleInfo(
            name="TableStyleMedium4",
            showFirstColumn=False,
            showLastColumn=False,
            showRowStripes=True,
            showColumnStripes=False,
        )
        sheet.add_table(table)
        widths = {
            "A": 20,
            "B": 20,
            "C": 26,
            "D": 30,
            "E": 18,
            "F": 32,
            "G": 22,
            "H": 18,
            "I": 10,
            "J": 18,
            "K": 18,
            "L": 10,
            "M": 18,
            "N": 14,
            "O": 14,
            "P": 18,
            "Q": 16,
            "R": 18,
            "S": 18,
            "T": 42,
            "U": 24,
            "V": 24,
        }
        for column, width in widths.items():
            sheet.column_dimensions[column].width = width
        for row in sheet.iter_rows(min_row=2):
            row[1].number_format = "dd/mm/yyyy hh:mm"
            row[20].number_format = "dd/mm/yyyy hh:mm"
            row[21].number_format = "dd/mm/yyyy hh:mm"

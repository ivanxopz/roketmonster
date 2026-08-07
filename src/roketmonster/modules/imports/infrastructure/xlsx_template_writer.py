"""Generador seguro de la plantilla XLSX oficial."""

from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.worksheet.worksheet import Worksheet

from roketmonster.modules.imports.application.ports import OrderTemplateWriter
from roketmonster.modules.imports.application.template import OFFICIAL_TEMPLATE_COLUMNS


class XlsxOrderTemplateWriter(OrderTemplateWriter):
    def write(self, path: Path) -> Path:
        destination = path.with_suffix(".xlsx").resolve()
        destination.parent.mkdir(parents=True, exist_ok=True)
        workbook = Workbook()
        orders = workbook.active
        if not isinstance(orders, Worksheet):
            raise RuntimeError("No se pudo crear la hoja de pedidos.")
        orders.title = "Pedidos"
        headers = [header for _, header in OFFICIAL_TEMPLATE_COLUMNS]
        orders.append(headers)
        orders.freeze_panes = "A2"
        orders.auto_filter.ref = "A1:N1"
        orders.row_dimensions[1].height = 28
        for index, cell in enumerate(orders[1], start=1):
            cell.fill = PatternFill("solid", fgColor="6C55F7")
            cell.font = Font(color="FFFFFF", bold=True)
            cell.alignment = Alignment(horizontal="center", vertical="center")
            orders.column_dimensions[get_column_letter(index)].width = 18 if index != 14 else 28

        status_validation = DataValidation(
            type="list",
            formula1='"pendiente,confirmado,preparando,listo,enviado,entregado,cancelado"',
        )
        orders.add_data_validation(status_validation)
        status_validation.add("L2:L10001")

        instructions = workbook.create_sheet("Instrucciones")
        instructions.append(["Cómo completar la plantilla ROKETMONSTER"])
        instructions.append(
            ["Una fila representa un producto. Repite el Pedido si tiene varios productos."]
        )
        instructions.append(
            ["Obligatorios", "Pedido, Fecha, Cliente, Producto, Cantidad y un precio."]
        )
        instructions.append(["Fecha", "AAAA-MM-DD o DD/MM/AAAA."])
        instructions.append(
            ["Precio", "Completa Precio unitario o Total línea; no es necesario usar ambos."]
        )
        instructions.append(
            ["Estado", "pendiente, confirmado, preparando, listo, enviado, entregado o cancelado."]
        )
        instructions.append(["Ejemplo", "RM-1001 | 2026-08-06 | Ana Pérez | Agenda | 2 | 6500"])
        instructions.column_dimensions["A"].width = 22
        instructions.column_dimensions["B"].width = 86
        instructions["A1"].font = Font(size=16, bold=True, color="6C55F7")
        workbook.save(destination)
        workbook.close()
        return destination

"""Generación de documentos internos A4 mediante ReportLab."""

from __future__ import annotations

from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    HRFlowable,
    KeepTogether,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from roketmonster.modules.orders.domain.models import OrderStatus, SalesOrder
from roketmonster.modules.printing.application.ports import OrderDocumentRenderer
from roketmonster.modules.printing.domain.models import DocumentKind

PURPLE = colors.HexColor("#6246E5")
INK = colors.HexColor("#202536")
MUTED = colors.HexColor("#697086")
LINE = colors.HexColor("#DEE2ED")
PALE = colors.HexColor("#F2F0FF")

DOCUMENT_TITLES = {
    DocumentKind.ORDER_SHEET: "Ficha interna de pedido",
    DocumentKind.PICKING_LIST: "Lista de preparación",
    DocumentKind.DISPATCH_LIST: "Lista de despacho",
}

STATUS_NAMES = {
    OrderStatus.DRAFT: "Borrador",
    OrderStatus.PENDING_REVIEW: "Pendiente",
    OrderStatus.CONFIRMED: "Confirmado",
    OrderStatus.PREPARING: "Preparando",
    OrderStatus.READY: "Listo",
    OrderStatus.SHIPPED: "Enviado",
    OrderStatus.DELIVERED: "Entregado",
    OrderStatus.CANCELLED: "Cancelado",
}


class ReportLabOrderRenderer(OrderDocumentRenderer):
    def render(self, order: SalesOrder, kind: DocumentKind, output_path: Path) -> Path:
        if kind not in DOCUMENT_TITLES:
            raise ValueError("El PDF externo no se genera dentro de ROKETMONSTER.")
        output_path = output_path.resolve()
        output_path.parent.mkdir(parents=True, exist_ok=True)
        document = SimpleDocTemplate(
            str(output_path),
            pagesize=A4,
            rightMargin=16 * mm,
            leftMargin=16 * mm,
            topMargin=17 * mm,
            bottomMargin=17 * mm,
            title=f"{DOCUMENT_TITLES[kind]} - {order.source_order_id}",
            author="ROKETMONSTER",
            subject="Documento operativo interno",
        )
        styles = self._styles()
        story = [
            Paragraph("ROKETMONSTER", styles["brand"]),
            Paragraph(DOCUMENT_TITLES[kind], styles["title"]),
            Spacer(1, 3 * mm),
            HRFlowable(width="100%", thickness=1.2, color=PURPLE),
            Spacer(1, 5 * mm),
            self._summary_table(order, styles),
            Spacer(1, 6 * mm),
            Paragraph("Cliente", styles["heading"]),
            self._customer_table(order, styles),
            Spacer(1, 6 * mm),
            Paragraph("Productos", styles["heading"]),
            self._items_table(order, kind, styles),
        ]
        if kind == DocumentKind.ORDER_SHEET:
            story.extend([Spacer(1, 4 * mm), self._totals_table(order, styles)])
        if order.notes:
            story.extend(
                [
                    Spacer(1, 6 * mm),
                    Paragraph("Notas e instrucciones", styles["heading"]),
                    Paragraph(escape(order.notes), styles["body_box"]),
                ]
            )
        story.extend(
            [
                Spacer(1, 4 * mm),
                KeepTogether([self._completion_area(kind, styles)]),
            ]
        )
        document.build(story, onFirstPage=self._footer, onLaterPages=self._footer)
        return output_path

    @staticmethod
    def _styles() -> dict[str, ParagraphStyle]:
        base = getSampleStyleSheet()
        return {
            "brand": ParagraphStyle(
                "Brand",
                parent=base["Normal"],
                fontName="Helvetica-Bold",
                fontSize=10,
                textColor=PURPLE,
                leading=12,
                spaceAfter=2,
            ),
            "title": ParagraphStyle(
                "Title",
                parent=base["Title"],
                fontName="Helvetica-Bold",
                fontSize=22,
                leading=26,
                textColor=INK,
                alignment=0,
                spaceAfter=0,
            ),
            "heading": ParagraphStyle(
                "Heading",
                parent=base["Heading2"],
                fontName="Helvetica-Bold",
                fontSize=10,
                leading=13,
                textColor=INK,
                spaceAfter=3 * mm,
            ),
            "body": ParagraphStyle(
                "Body",
                parent=base["BodyText"],
                fontName="Helvetica",
                fontSize=8.5,
                leading=11,
                textColor=INK,
            ),
            "small": ParagraphStyle(
                "Small",
                parent=base["BodyText"],
                fontName="Helvetica",
                fontSize=7.5,
                leading=9,
                textColor=MUTED,
            ),
            "body_box": ParagraphStyle(
                "BodyBox",
                parent=base["BodyText"],
                fontName="Helvetica",
                fontSize=8.5,
                leading=12,
                textColor=INK,
                borderColor=LINE,
                borderWidth=0.7,
                borderPadding=8,
                backColor=colors.white,
            ),
            "right": ParagraphStyle(
                "Right",
                parent=base["BodyText"],
                fontName="Helvetica-Bold",
                fontSize=8.5,
                leading=11,
                textColor=INK,
                alignment=TA_RIGHT,
            ),
        }

    @staticmethod
    def _summary_table(order: SalesOrder, styles: dict[str, ParagraphStyle]) -> Table:
        rows = [
            [
                Paragraph("PEDIDO", styles["small"]),
                Paragraph("FECHA", styles["small"]),
                Paragraph("ESTADO", styles["small"]),
                Paragraph("ORIGEN", styles["small"]),
            ],
            [
                Paragraph(escape(order.source_order_id), styles["body"]),
                Paragraph(order.placed_at.strftime("%d/%m/%Y %H:%M"), styles["body"]),
                Paragraph(STATUS_NAMES[order.status], styles["body"]),
                Paragraph(escape(order.source), styles["body"]),
            ],
        ]
        table = Table(rows, colWidths=[45 * mm, 45 * mm, 42 * mm, 45 * mm])
        table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, -1), PALE),
                    ("BOX", (0, 0), (-1, -1), 0.7, LINE),
                    ("INNERGRID", (0, 0), (-1, -1), 0.4, LINE),
                    ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                    ("TOPPADDING", (0, 0), (-1, -1), 6),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
                ]
            )
        )
        return table

    @staticmethod
    def _customer_table(order: SalesOrder, styles: dict[str, ParagraphStyle]) -> Table:
        rows = [
            [
                Paragraph("Nombre", styles["small"]),
                Paragraph(escape(order.customer.name), styles["body"]),
            ],
            [
                Paragraph("Correo", styles["small"]),
                Paragraph(escape(order.customer.email or "-"), styles["body"]),
            ],
            [
                Paragraph("Teléfono", styles["small"]),
                Paragraph(escape(order.customer.phone or "-"), styles["body"]),
            ],
            [
                Paragraph("Tienda", styles["small"]),
                Paragraph(escape(order.store_id or "Predeterminada"), styles["body"]),
            ],
        ]
        table = Table(rows, colWidths=[34 * mm, 143 * mm])
        table.setStyle(
            TableStyle(
                [
                    ("BOX", (0, 0), (-1, -1), 0.7, LINE),
                    ("INNERGRID", (0, 0), (-1, -1), 0.4, LINE),
                    ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#F7F8FB")),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("TOPPADDING", (0, 0), (-1, -1), 5),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                ]
            )
        )
        return table

    @staticmethod
    def _items_table(
        order: SalesOrder,
        kind: DocumentKind,
        styles: dict[str, ParagraphStyle],
    ) -> Table:
        rows: list[list[Any]]
        if kind == DocumentKind.ORDER_SHEET:
            headers = ["SKU", "Producto", "Cant.", "Unitario", "Total"]
            widths = [29 * mm, 76 * mm, 18 * mm, 27 * mm, 27 * mm]
            rows = [
                [
                    Paragraph(escape(item.sku or "-"), styles["body"]),
                    Paragraph(escape(item.name), styles["body"]),
                    str(item.quantity),
                    ReportLabOrderRenderer._money(order.currency, item.unit_price),
                    ReportLabOrderRenderer._money(order.currency, item.total),
                ]
                for item in order.items
            ]
        elif kind == DocumentKind.PICKING_LIST:
            headers = ["OK", "SKU", "Producto", "Cantidad"]
            widths = [17 * mm, 35 * mm, 95 * mm, 30 * mm]
            rows = [
                [
                    "[  ]",
                    Paragraph(escape(item.sku or "-"), styles["body"]),
                    Paragraph(escape(item.name), styles["body"]),
                    str(item.quantity),
                ]
                for item in order.items
            ]
        else:
            headers = ["OK", "Producto", "Cantidad", "Observación"]
            widths = [17 * mm, 82 * mm, 25 * mm, 53 * mm]
            rows = [
                [
                    "[  ]",
                    Paragraph(escape(item.name), styles["body"]),
                    str(item.quantity),
                    "",
                ]
                for item in order.items
            ]
        data: list[list[Any]] = [
            [Paragraph(header, styles["small"]) for header in headers],
            *rows,
        ]
        table = Table(data, colWidths=widths, repeatRows=1)
        table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), INK),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("BOX", (0, 0), (-1, -1), 0.7, LINE),
                    ("INNERGRID", (0, 0), (-1, -1), 0.4, LINE),
                    ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                    ("ALIGN", (2, 1), (-1, -1), "CENTER"),
                    ("TOPPADDING", (0, 0), (-1, -1), 6),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
                ]
            )
        )
        return table

    @staticmethod
    def _totals_table(order: SalesOrder, styles: dict[str, ParagraphStyle]) -> Table:
        data = [
            ["Subtotal", ReportLabOrderRenderer._money(order.currency, order.subtotal)],
            ["Despacho", ReportLabOrderRenderer._money(order.currency, order.shipping_total)],
            ["Descuento", ReportLabOrderRenderer._money(order.currency, order.discount_total)],
            ["TOTAL", ReportLabOrderRenderer._money(order.currency, order.grand_total)],
        ]
        rows: list[list[Any]] = [
            [Paragraph(label, styles["small"]), Paragraph(value, styles["right"])]
            for label, value in data
        ]
        table = Table(rows, colWidths=[32 * mm, 40 * mm], hAlign="RIGHT")
        table.setStyle(
            TableStyle(
                [
                    ("LINEABOVE", (0, -1), (-1, -1), 1.2, PURPLE),
                    ("TOPPADDING", (0, 0), (-1, -1), 4),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                ]
            )
        )
        return table

    @staticmethod
    def _completion_area(kind: DocumentKind, styles: dict[str, ParagraphStyle]) -> Table:
        if kind == DocumentKind.ORDER_SHEET:
            labels = ["Revisado por", "Fecha", "Firma"]
        elif kind == DocumentKind.PICKING_LIST:
            labels = ["Preparado por", "Control final", "Fecha"]
        else:
            labels = ["Empacado por", "Transportista", "Fecha"]
        rows: list[list[Any]] = [
            [Paragraph(label, styles["small"]) for label in labels],
            ["", "", ""],
        ]
        table = Table(rows, colWidths=[59 * mm, 59 * mm, 59 * mm], rowHeights=[6 * mm, 11 * mm])
        table.setStyle(
            TableStyle(
                [
                    ("BOX", (0, 0), (-1, -1), 0.7, LINE),
                    ("INNERGRID", (0, 0), (-1, -1), 0.4, LINE),
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#F7F8FB")),
                    ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ]
            )
        )
        return table

    @staticmethod
    def _money(currency: str, amount) -> str:
        return f"{currency} {amount:,.0f}".replace(",", ".")

    @staticmethod
    def _footer(canvas, document) -> None:
        canvas.saveState()
        canvas.setStrokeColor(LINE)
        canvas.line(16 * mm, 12 * mm, A4[0] - 16 * mm, 12 * mm)
        canvas.setFont("Helvetica", 7)
        canvas.setFillColor(MUTED)
        canvas.drawString(16 * mm, 8 * mm, "Documento operativo interno - No es un DTE")
        canvas.drawRightString(
            A4[0] - 16 * mm,
            8 * mm,
            f"Página {document.page}",
        )
        canvas.restoreState()

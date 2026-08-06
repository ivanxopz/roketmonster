"""Listado operativo de pedidos."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from roketmonster.modules.orders.application.repositories import OrderRepository
from roketmonster.modules.orders.domain.models import OrderStatus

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


class OrdersPage(QWidget):
    def __init__(self, repository: OrderRepository):
        super().__init__()
        self._repository = repository
        self._build_ui()
        self.refresh()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 24, 28, 24)
        layout.setSpacing(16)

        header = QHBoxLayout()
        titles = QVBoxLayout()
        title = QLabel("Pedidos")
        title.setObjectName("pageTitle")
        subtitle = QLabel("Una vista común para todos tus canales de venta.")
        subtitle.setObjectName("pageSubtitle")
        titles.addWidget(title)
        titles.addWidget(subtitle)
        header.addLayout(titles)
        header.addStretch()
        refresh_button = QPushButton("Actualizar")
        refresh_button.setObjectName("secondaryButton")
        refresh_button.clicked.connect(self.refresh)
        header.addWidget(refresh_button)
        layout.addLayout(header)

        metric_card = QFrame()
        metric_card.setObjectName("card")
        metric_card.setMaximumHeight(90)
        metric_layout = QVBoxLayout(metric_card)
        metric_layout.setContentsMargins(18, 13, 18, 13)
        metric_caption = QLabel("PEDIDOS REGISTRADOS")
        metric_caption.setObjectName("pageSubtitle")
        self.total_label = QLabel("0")
        self.total_label.setObjectName("metric")
        metric_layout.addWidget(metric_caption)
        metric_layout.addWidget(self.total_label)
        layout.addWidget(metric_card)

        self.table = QTableWidget(0, 7)
        self.table.setHorizontalHeaderLabels(
            ["Pedido", "Fecha", "Cliente", "Estado", "Productos", "Total", "Origen"]
        )
        self.table.setAlternatingRowColors(True)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.verticalHeader().setVisible(False)
        header_view = self.table.horizontalHeader()
        header_view.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        header_view.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        layout.addWidget(self.table, 1)

        self.empty_label = QLabel(
            "Aún no hay pedidos. Importa un archivo o registra uno manualmente."
        )
        self.empty_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty_label.setObjectName("pageSubtitle")
        layout.addWidget(self.empty_label)

    def refresh(self) -> None:
        orders = self._repository.list(limit=1000)
        self.table.setRowCount(len(orders))
        self.total_label.setText(str(len(orders)))
        self.empty_label.setVisible(not orders)
        self.table.setVisible(bool(orders))
        for row_index, order in enumerate(orders):
            values = (
                order.source_order_id,
                order.placed_at.strftime("%d/%m/%Y %H:%M"),
                order.customer.name,
                STATUS_NAMES[order.status],
                str(sum(item.quantity for item in order.items)),
                f"{order.currency} {order.grand_total:,.0f}".replace(",", "."),
                order.source,
            )
            for column_index, value in enumerate(values):
                self.table.setItem(row_index, column_index, QTableWidgetItem(value))

"""Formulario de registro manual de un pedido."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import cast

from pydantic import ValidationError
from PySide6.QtCore import QDateTime, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QDateTimeEdit,
    QDoubleSpinBox,
    QFormLayout,
    QFrame,
    QGridLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from roketmonster.modules.imports.application.services import ManualOrderService
from roketmonster.modules.orders.domain.models import (
    Customer,
    OrderItem,
    OrderStatus,
    SalesOrder,
)
from roketmonster.presentation.desktop.pages.orders_page import STATUS_NAMES


class ManualPage(QWidget):
    saved = Signal()

    def __init__(self, service: ManualOrderService):
        super().__init__()
        self._service = service
        self._build_ui()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 24, 28, 24)
        layout.setSpacing(16)

        title = QLabel("Registro manual")
        title.setObjectName("pageTitle")
        subtitle = QLabel("Crea un pedido cuando no exista un archivo o integración disponible.")
        subtitle.setObjectName("pageSubtitle")
        layout.addWidget(title)
        layout.addWidget(subtitle)

        card = QFrame()
        card.setObjectName("card")
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(20, 18, 20, 18)
        card_layout.setSpacing(16)

        grid = QGridLayout()
        grid.setHorizontalSpacing(28)
        grid.setVerticalSpacing(14)
        order_form = QFormLayout()
        customer_form = QFormLayout()
        product_form = QFormLayout()

        self.order_id = QLineEdit()
        self.order_id.setPlaceholderText("Ej.: WEB-1042")
        self.placed_at = QDateTimeEdit(QDateTime.currentDateTime())
        self.placed_at.setCalendarPopup(True)
        self.placed_at.setDisplayFormat("dd/MM/yyyy HH:mm")
        self.status = QComboBox()
        for status, display_name in STATUS_NAMES.items():
            self.status.addItem(display_name, status)
        self.status.setCurrentIndex(self.status.findData(OrderStatus.PENDING_REVIEW))
        self.store_id = QLineEdit()
        self.store_id.setPlaceholderText("Opcional")
        order_form.addRow("Número de pedido *", self.order_id)
        order_form.addRow("Fecha *", self.placed_at)
        order_form.addRow("Estado", self.status)
        order_form.addRow("Tienda", self.store_id)

        self.customer_name = QLineEdit()
        self.customer_email = QLineEdit()
        self.customer_phone = QLineEdit()
        customer_form.addRow("Cliente *", self.customer_name)
        customer_form.addRow("Correo", self.customer_email)
        customer_form.addRow("Teléfono", self.customer_phone)

        self.product_name = QLineEdit()
        self.sku = QLineEdit()
        self.quantity = QSpinBox()
        self.quantity.setRange(1, 100_000)
        self.unit_price = QDoubleSpinBox()
        self.unit_price.setRange(0, 999_999_999)
        self.unit_price.setDecimals(2)
        self.unit_price.setPrefix("$ ")
        self.currency = QComboBox()
        self.currency.addItems(["CLP", "USD", "EUR"])
        product_form.addRow("Producto *", self.product_name)
        product_form.addRow("SKU", self.sku)
        product_form.addRow("Cantidad *", self.quantity)
        product_form.addRow("Precio unitario *", self.unit_price)
        product_form.addRow("Moneda", self.currency)

        grid.addLayout(self._section("Pedido", order_form), 0, 0)
        grid.addLayout(self._section("Cliente", customer_form), 0, 1)
        grid.addLayout(self._section("Producto", product_form), 1, 0, 1, 2)
        card_layout.addLayout(grid)

        notes_label = QLabel("Notas")
        notes_label.setObjectName("sectionTitle")
        self.notes = QTextEdit()
        self.notes.setMaximumHeight(80)
        self.notes.setPlaceholderText("Indicaciones internas, entrega u observaciones")
        card_layout.addWidget(notes_label)
        card_layout.addWidget(self.notes)

        self.result_label = QLabel("Completa los campos obligatorios y revisa antes de guardar.")
        self.result_label.setWordWrap(True)
        self.result_label.setObjectName("warning")
        card_layout.addWidget(self.result_label)
        save_button = QPushButton("Revisar y guardar pedido")
        save_button.setObjectName("primaryButton")
        save_button.clicked.connect(self.save_order)
        card_layout.addWidget(save_button)
        layout.addWidget(card)
        layout.addStretch()

    @staticmethod
    def _section(title_text: str, form: QFormLayout) -> QVBoxLayout:
        section = QVBoxLayout()
        title = QLabel(title_text)
        title.setObjectName("sectionTitle")
        section.addWidget(title)
        section.addLayout(form)
        return section

    def build_order(self) -> SalesOrder:
        placed_at = cast(datetime, self.placed_at.dateTime().toPython())
        if placed_at.tzinfo is None:
            placed_at = placed_at.astimezone()
        quantity = self.quantity.value()
        unit_price = Decimal(str(self.unit_price.value()))
        total = unit_price * quantity
        return SalesOrder(
            source="manual",
            source_order_id=self.order_id.text().strip(),
            store_id=self.store_id.text().strip() or None,
            status=self.status.currentData(),
            placed_at=placed_at,
            customer=Customer(
                name=self.customer_name.text().strip(),
                email=self.customer_email.text().strip() or None,
                phone=self.customer_phone.text().strip() or None,
            ),
            items=[
                OrderItem(
                    sku=self.sku.text().strip() or None,
                    name=self.product_name.text().strip(),
                    quantity=quantity,
                    unit_price=unit_price,
                    total=total,
                )
            ],
            currency=self.currency.currentText(),
            subtotal=total,
            grand_total=total,
            notes=self.notes.toPlainText().strip() or None,
        )

    def save_order(self) -> None:
        try:
            order = self.build_order()
        except ValidationError as error:
            message = "\n".join(
                f"{'.'.join(str(part) for part in issue['loc'])}: {issue['msg']}"
                for issue in error.errors()[:6]
            )
            self._show_result(message, "error")
            return
        answer = QMessageBox.question(
            self,
            "Confirmar pedido",
            f"¿Guardar el pedido {order.source_order_id} por {order.currency} {order.grand_total}?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            self._service.register(order, confirmed=True)
        except Exception as error:
            self._show_result(str(error), "error")
            return
        self._show_result(f"Pedido {order.source_order_id} guardado correctamente.", "success")
        self.saved.emit()

    def _show_result(self, message: str, state: str) -> None:
        self.result_label.setText(message)
        self.result_label.setObjectName(state)
        self.result_label.style().unpolish(self.result_label)
        self.result_label.style().polish(self.result_label)

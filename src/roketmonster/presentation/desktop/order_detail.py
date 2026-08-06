"""Ficha editable y trazable de un pedido."""

from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from roketmonster.modules.orders.application.services import (
    OrderManagementService,
    OrderReference,
)
from roketmonster.modules.orders.domain.models import OrderStatus
from roketmonster.presentation.desktop.labels import EVENT_NAMES, STATUS_NAMES


class OrderDetailDialog(QDialog):
    changed = Signal()

    def __init__(
        self,
        service: OrderManagementService,
        reference: OrderReference,
        parent: QWidget | None = None,
    ):
        super().__init__(parent)
        self._service = service
        self._reference = reference
        self.setWindowTitle(f"Pedido {reference.source_order_id}")
        self.resize(780, 620)
        self.setMinimumSize(680, 520)
        self._build_ui()
        self.reload()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 20, 22, 18)
        layout.setSpacing(14)

        header = QHBoxLayout()
        titles = QVBoxLayout()
        self.title_label = QLabel()
        self.title_label.setObjectName("pageTitle")
        self.summary_label = QLabel()
        self.summary_label.setObjectName("pageSubtitle")
        titles.addWidget(self.title_label)
        titles.addWidget(self.summary_label)
        header.addLayout(titles)
        header.addStretch()
        self.status_combo = QComboBox()
        for status, label in STATUS_NAMES.items():
            self.status_combo.addItem(label, status)
        change_status = QPushButton("Cambiar estado")
        change_status.setObjectName("primaryButton")
        change_status.clicked.connect(self.change_status)
        header.addWidget(self.status_combo)
        header.addWidget(change_status)
        layout.addLayout(header)

        tabs = QTabWidget()
        tabs.addTab(self._build_general_tab(), "Información")
        tabs.addTab(self._build_items_tab(), "Productos")
        tabs.addTab(self._build_history_tab(), "Seguimiento")
        layout.addWidget(tabs, 1)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _build_general_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        form = QFormLayout()
        self.customer_name = QLineEdit()
        self.customer_email = QLineEdit()
        self.customer_phone = QLineEdit()
        self.source_label = QLabel()
        self.store_label = QLabel()
        self.date_label = QLabel()
        self.total_label = QLabel()
        form.addRow("Cliente *", self.customer_name)
        form.addRow("Correo", self.customer_email)
        form.addRow("Teléfono", self.customer_phone)
        form.addRow("Origen", self.source_label)
        form.addRow("Tienda", self.store_label)
        form.addRow("Fecha", self.date_label)
        form.addRow("Total", self.total_label)
        layout.addLayout(form)
        layout.addWidget(QLabel("Notas internas"))
        self.notes = QTextEdit()
        self.notes.setMaximumHeight(100)
        layout.addWidget(self.notes)
        save_button = QPushButton("Guardar cambios")
        save_button.setObjectName("secondaryButton")
        save_button.clicked.connect(self.save_details)
        save_row = QHBoxLayout()
        save_row.addStretch()
        save_row.addWidget(save_button)
        layout.addLayout(save_row)
        layout.addStretch()
        return page

    def _build_items_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        self.items_table = QTableWidget(0, 5)
        self.items_table.setHorizontalHeaderLabels(
            ["SKU", "Producto", "Cantidad", "Precio unitario", "Total"]
        )
        self.items_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.items_table.verticalHeader().setVisible(False)
        self.items_table.horizontalHeader().setSectionResizeMode(
            1, QHeaderView.ResizeMode.Stretch
        )
        layout.addWidget(self.items_table)
        return page

    def _build_history_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        self.history_table = QTableWidget(0, 4)
        self.history_table.setHorizontalHeaderLabels(["Fecha", "Evento", "Cambio", "Detalle"])
        self.history_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.history_table.verticalHeader().setVisible(False)
        self.history_table.horizontalHeader().setSectionResizeMode(
            3, QHeaderView.ResizeMode.Stretch
        )
        layout.addWidget(self.history_table)
        return page

    def reload(self) -> None:
        order = self._service.get(self._reference)
        self.title_label.setText(f"Pedido {order.source_order_id}")
        self.summary_label.setText(
            f"{order.customer.name} · {sum(item.quantity for item in order.items)} unidades"
        )
        self.status_combo.setCurrentIndex(self.status_combo.findData(order.status))
        self.customer_name.setText(order.customer.name)
        self.customer_email.setText(order.customer.email or "")
        self.customer_phone.setText(order.customer.phone or "")
        self.source_label.setText(order.source)
        self.store_label.setText(order.store_id or "Predeterminada")
        self.date_label.setText(order.placed_at.strftime("%d/%m/%Y %H:%M"))
        self.total_label.setText(
            f"{order.currency} {order.grand_total:,.0f}".replace(",", ".")
        )
        self.notes.setPlainText(order.notes or "")
        self._load_items(order.items, order.currency)
        self._load_history()

    def _load_items(self, items, currency: str) -> None:
        self.items_table.setRowCount(len(items))
        for row_index, item in enumerate(items):
            values = (
                item.sku or "—",
                item.name,
                str(item.quantity),
                f"{currency} {item.unit_price:,.0f}".replace(",", "."),
                f"{currency} {item.total:,.0f}".replace(",", "."),
            )
            for column_index, value in enumerate(values):
                self.items_table.setItem(row_index, column_index, QTableWidgetItem(value))

    def _load_history(self) -> None:
        history = self._service.history(self._reference)
        self.history_table.setRowCount(len(history))
        for row_index, event in enumerate(history):
            transition = ""
            if event.previous_status or event.new_status:
                previous = STATUS_NAMES[event.previous_status] if event.previous_status else "—"
                new = STATUS_NAMES[event.new_status] if event.new_status else "—"
                transition = f"{previous} → {new}"
            values = (
                event.occurred_at.strftime("%d/%m/%Y %H:%M"),
                EVENT_NAMES.get(event.event_type, event.event_type),
                transition,
                event.message or "",
            )
            for column_index, value in enumerate(values):
                self.history_table.setItem(row_index, column_index, QTableWidgetItem(value))

    def change_status(self) -> None:
        order = self._service.get(self._reference)
        new_status = OrderStatus(self.status_combo.currentData())
        if new_status == order.status:
            return
        answer = QMessageBox.question(
            self,
            "Confirmar cambio",
            f"¿Cambiar de {STATUS_NAMES[order.status]} a {STATUS_NAMES[new_status]}?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            self.status_combo.setCurrentIndex(self.status_combo.findData(order.status))
            return
        try:
            self._service.change_status(self._reference, new_status, confirmed=True)
        except Exception as error:
            QMessageBox.critical(self, "No fue posible cambiar el estado", str(error))
            return
        self.reload()
        self.changed.emit()

    def save_details(self) -> None:
        answer = QMessageBox.question(
            self,
            "Confirmar edición",
            "¿Guardar los cambios en los datos del pedido?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            self._service.update_details(
                self._reference,
                customer_name=self.customer_name.text().strip(),
                customer_email=self.customer_email.text().strip() or None,
                customer_phone=self.customer_phone.text().strip() or None,
                notes=self.notes.toPlainText().strip() or None,
                confirmed=True,
            )
        except Exception as error:
            QMessageBox.critical(self, "No fue posible guardar", str(error))
            return
        self.reload()
        self.changed.emit()

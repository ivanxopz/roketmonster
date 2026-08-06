"""Vista previa y confirmación de correos de venta locales."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from roketmonster.modules.email_ingestion.application.services import EmailIngestionService
from roketmonster.modules.email_ingestion.domain.models import EmailPreview
from roketmonster.modules.orders.application.services import OrderManagementService, OrderReference


class EmailPage(QWidget):
    imported = Signal()

    def __init__(self, service: EmailIngestionService, orders: OrderManagementService):
        super().__init__()
        self._service = service
        self._orders = orders
        self._preview: EmailPreview | None = None
        self._build_ui()
        self.refresh()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(30, 26, 30, 24)
        layout.setSpacing(14)
        title = QLabel("Importar correo de venta")
        title.setObjectName("pageTitle")
        subtitle = QLabel(
            "Lee un .eml local, detecta pedido, productos y PDF; nada se guarda sin confirmar."
        )
        subtitle.setObjectName("pageSubtitle")
        layout.addWidget(title)
        layout.addWidget(subtitle)

        card = QFrame()
        card.setObjectName("card")
        file_layout = QHBoxLayout(card)
        file_layout.setContentsMargins(16, 14, 16, 14)
        self.path_input = QLineEdit()
        self.path_input.setReadOnly(True)
        self.path_input.setPlaceholderText("Seleccione un correo exportado en formato .eml")
        choose = QPushButton("Seleccionar EML")
        choose.setObjectName("secondaryButton")
        choose.clicked.connect(self.choose_file)
        file_layout.addWidget(self.path_input, 1)
        file_layout.addWidget(choose)
        layout.addWidget(card)

        self.result_label = QLabel("Aún no se ha analizado un correo.")
        self.result_label.setObjectName("warning")
        self.result_label.setWordWrap(True)
        layout.addWidget(self.result_label)

        target_row = QHBoxLayout()
        self.summary_label = QLabel("Pedido: —")
        self.summary_label.setObjectName("sectionTitle")
        target_row.addWidget(self.summary_label, 1)
        target_row.addWidget(QLabel("Asociar a"))
        self.target_combo = QComboBox()
        self.target_combo.setMinimumWidth(280)
        self.target_combo.currentIndexChanged.connect(self._update_commit_state)
        target_row.addWidget(self.target_combo)
        layout.addLayout(target_row)

        tables = QHBoxLayout()
        self.items_table = QTableWidget(0, 2)
        self.items_table.setHorizontalHeaderLabels(["Producto detectado", "Cantidad"])
        self.items_table.verticalHeader().setVisible(False)
        self.items_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.items_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.attachments_table = QTableWidget(0, 3)
        self.attachments_table.setHorizontalHeaderLabels(["Documento", "Tipo", "Validación"])
        self.attachments_table.verticalHeader().setVisible(False)
        self.attachments_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.attachments_table.horizontalHeader().setSectionResizeMode(
            0, QHeaderView.ResizeMode.Stretch
        )
        tables.addWidget(self.items_table, 1)
        tables.addWidget(self.attachments_table, 1)
        layout.addLayout(tables, 1)

        actions = QHBoxLayout()
        self.history_label = QLabel()
        self.history_label.setObjectName("pageSubtitle")
        actions.addWidget(self.history_label)
        actions.addStretch()
        self.import_button = QPushButton("Confirmar e importar")
        self.import_button.setObjectName("primaryButton")
        self.import_button.setEnabled(False)
        self.import_button.clicked.connect(self.commit_import)
        actions.addWidget(self.import_button)
        layout.addLayout(actions)

    def refresh(self) -> None:
        selected = self.target_combo.currentData() if self.target_combo.count() else None
        self.target_combo.blockSignals(True)
        self.target_combo.clear()
        self.target_combo.addItem("Detección automática / crear pedido", None)
        for order in self._orders.search(limit=1000):
            reference = OrderReference(order.source, order.source_order_id, order.store_id)
            self.target_combo.addItem(f"{order.source_order_id} · {order.customer.name}", reference)
        if selected is not None:
            self.target_combo.setCurrentIndex(max(self.target_combo.findData(selected), 0))
        self.target_combo.blockSignals(False)
        self.history_label.setText(f"Correos confirmados: {len(self._service.history(limit=100))}")
        self._update_commit_state()

    def choose_file(self) -> None:
        file_name, _ = QFileDialog.getOpenFileName(
            self, "Seleccionar correo", "", "Correo exportado (*.eml)"
        )
        if file_name:
            self.load_file(Path(file_name))

    def load_file(self, path: Path) -> None:
        self.path_input.setText(str(path))
        try:
            self._preview = self._service.preview(path)
        except Exception as error:
            self._preview = None
            self.result_label.setObjectName("error")
            self.result_label.setText(str(error))
            self._repolish(self.result_label)
        self._render_preview()

    def _render_preview(self) -> None:
        preview = self._preview
        self.items_table.setRowCount(len(preview.items) if preview else 0)
        self.attachments_table.setRowCount(len(preview.attachments) if preview else 0)
        if preview is None:
            self.summary_label.setText("Pedido: —")
            self._update_commit_state()
            return
        association = (
            preview.matched_reference.source_order_id
            if preview.matched_reference
            else "nuevo / selección manual"
        )
        self.summary_label.setText(
            f"Pedido: {preview.order_id_candidate or 'no detectado'} · Asociación: {association}"
        )
        for row, item in enumerate(preview.items):
            self.items_table.setItem(row, 0, QTableWidgetItem(item.name))
            self.items_table.setItem(row, 1, QTableWidgetItem(str(item.quantity)))
        for row, attachment in enumerate(preview.attachments):
            values = (
                attachment.file_name,
                attachment.document_type.value,
                "Válido" if attachment.valid else attachment.error or "Inválido",
            )
            for column, value in enumerate(values):
                self.attachments_table.setItem(row, column, QTableWidgetItem(value))
        details = [f"{preview.subject} · {preview.sender or 'remitente desconocido'}"]
        if preview.already_imported:
            details.append("Este correo ya fue importado.")
        details.extend(preview.issues)
        if preview.ignored_attachments:
            details.append("Ignorados: " + ", ".join(preview.ignored_attachments))
        self.result_label.setObjectName("success" if self._can_commit() else "warning")
        self.result_label.setText("\n".join(details))
        self._repolish(self.result_label)
        self._update_commit_state()

    def _can_commit(self) -> bool:
        if self._preview is None or self._preview.already_imported:
            return False
        if any(not item.valid for item in self._preview.attachments):
            return False
        return self._preview.can_commit or self.target_combo.currentData() is not None

    def _update_commit_state(self) -> None:
        self.import_button.setEnabled(self._can_commit())

    def commit_import(self) -> None:
        if not self._preview:
            return
        answer = QMessageBox.question(
            self,
            "Confirmar correo",
            "¿Asociar los datos y documentos mostrados al pedido seleccionado?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            self._service.commit(
                self._preview, target_reference=self.target_combo.currentData(), confirmed=True
            )
        except Exception as error:
            QMessageBox.critical(self, "No fue posible importar", str(error))
            return
        self._preview = None
        self.path_input.clear()
        self.refresh()
        self.imported.emit()

    @staticmethod
    def _repolish(widget: QWidget) -> None:
        widget.style().unpolish(widget)
        widget.style().polish(widget)

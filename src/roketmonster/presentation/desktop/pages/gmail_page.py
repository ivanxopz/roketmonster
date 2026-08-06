"""Conexión Gmail de solo lectura con revisión humana."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

from PySide6.QtCore import QObject, QThread, Signal, Slot
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from roketmonster.modules.email_ingestion.application.gmail_sync import (
    GmailCandidate,
    GmailSyncResult,
)
from roketmonster.modules.email_ingestion.application.mailbox_sync import MailboxSyncService
from roketmonster.modules.orders.application.services import OrderManagementService, OrderReference


class _OperationWorker(QObject):
    succeeded = Signal(object)
    failed = Signal(str)
    finished = Signal()

    def __init__(self, operation: Callable[[], Any]):
        super().__init__()
        self._operation = operation

    @Slot()
    def run(self) -> None:
        try:
            self.succeeded.emit(self._operation())
        except Exception as error:
            self.failed.emit(str(error))
        finally:
            self.finished.emit()


class GmailPage(QWidget):
    imported = Signal()

    def __init__(
        self,
        service: MailboxSyncService,
        orders: OrderManagementService,
        *,
        provider: str = "Gmail",
    ):
        super().__init__()
        self._service = service
        self._orders = orders
        self._provider = provider
        self._candidates: list[GmailCandidate] = []
        self._next_cursor: str | None = None
        self._threads: set[QThread] = set()
        self._workers: set[_OperationWorker] = set()
        self._build_ui()
        self.refresh_orders()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(30, 26, 30, 24)
        layout.setSpacing(14)
        title = QLabel(f"Bandeja {self._provider}")
        title.setObjectName("pageTitle")
        subtitle = QLabel(
            f"Solo lectura: {self._provider} entrega candidatos y usted decide qué importar."
        )
        subtitle.setObjectName("pageSubtitle")
        layout.addWidget(title)
        layout.addWidget(subtitle)

        connection = QHBoxLayout()
        self.status_label = QLabel(
            f"{self._provider} aún no se ha verificado en esta sesión."
        )
        self.status_label.setObjectName("warning")
        connection.addWidget(self.status_label, 1)
        configure = QPushButton("Configurar OAuth")
        configure.setObjectName("secondaryButton")
        configure.clicked.connect(self.choose_credentials)
        self.connect_button = QPushButton(f"Conectar {self._provider}")
        self.connect_button.setObjectName("primaryButton")
        self.connect_button.clicked.connect(self.connect_gmail)
        self.sync_button = QPushButton("Buscar ventas")
        self.sync_button.setObjectName("secondaryButton")
        self.sync_button.clicked.connect(self.synchronize)
        disconnect = QPushButton("Desconectar")
        disconnect.setObjectName("secondaryButton")
        disconnect.clicked.connect(self.disconnect_gmail)
        connection.addWidget(configure)
        connection.addWidget(self.connect_button)
        connection.addWidget(self.sync_button)
        connection.addWidget(disconnect)
        layout.addLayout(connection)

        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(
            ["Asunto", "Remitente", "Pedido", "Productos", "PDF"]
        )
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.table.itemSelectionChanged.connect(self._selection_changed)
        layout.addWidget(self.table, 1)

        actions = QHBoxLayout()
        self.detail_label = QLabel("Seleccione Buscar ventas para cargar hasta 20 candidatos.")
        self.detail_label.setObjectName("pageSubtitle")
        self.detail_label.setWordWrap(True)
        actions.addWidget(self.detail_label, 1)
        actions.addWidget(QLabel("Asociar a"))
        self.target_combo = QComboBox()
        self.target_combo.setMinimumWidth(270)
        self.target_combo.currentIndexChanged.connect(self._selection_changed)
        actions.addWidget(self.target_combo)
        self.import_button = QPushButton("Confirmar e importar")
        self.import_button.setObjectName("primaryButton")
        self.import_button.setEnabled(False)
        self.import_button.clicked.connect(self.commit_selected)
        actions.addWidget(self.import_button)
        layout.addLayout(actions)

    def refresh_orders(self) -> None:
        self.target_combo.clear()
        self.target_combo.addItem("Detección automática / crear pedido", None)
        for order in self._orders.search(limit=1000):
            reference = OrderReference(order.source, order.source_order_id, order.store_id)
            self.target_combo.addItem(f"{order.source_order_id} · {order.customer.name}", reference)

    def choose_credentials(self) -> None:
        if self._provider.casefold() == "outlook":
            self._configure_outlook()
            return
        file_name, _ = QFileDialog.getOpenFileName(
            self, "Credenciales OAuth de Google", "", "Archivo JSON (*.json)"
        )
        if not file_name:
            return
        try:
            self._service.configure_client(Path(file_name))
        except Exception as error:
            QMessageBox.critical(self, "Credenciales no válidas", str(error))
            return
        self.status_label.setObjectName("success")
        self.status_label.setText("JSON OAuth validado localmente. Ahora conecte Gmail.")
        self._repolish(self.status_label)

    def _configure_outlook(self) -> None:
        client_id, accepted = QInputDialog.getText(
            self,
            "Configurar Microsoft OAuth",
            "Client ID de la aplicación registrada en Microsoft Entra:",
        )
        if not accepted or not client_id.strip():
            return
        tenant_id, accepted = QInputDialog.getText(
            self,
            "Tipo de cuentas",
            "Tenant ID (use common para cuentas personales y de empresa):",
            text="common",
        )
        if not accepted:
            return
        configure = getattr(self._service, "configure_application", None)
        try:
            if configure is None:
                raise RuntimeError("El adaptador Outlook no está disponible.")
            configure(client_id, tenant_id)
        except Exception as error:
            QMessageBox.critical(self, "Configuración no válida", str(error))
            return
        self.status_label.setObjectName("success")
        self.status_label.setText("Aplicación Microsoft validada. Ahora conecte Outlook.")
        self._repolish(self.status_label)

    def connect_gmail(self) -> None:
        self._run_background(
            self._service.connect,
            self._connected,
            f"Conectando {self._provider}: complete la autorización en el navegador…",
        )

    def _connected(self, account: object) -> None:
        self.status_label.setObjectName("success")
        self.status_label.setText(f"Conectado en modo solo lectura: {account}")
        self._repolish(self.status_label)

    def synchronize(self) -> None:
        self._run_background(
            lambda: self._service.synchronize(cursor=self._next_cursor, limit=20),
            self._sync_completed,
            "Buscando correos candidatos sin descargarlos al disco…",
        )

    def _sync_completed(self, result: object) -> None:
        if not isinstance(result, GmailSyncResult):
            return
        self._candidates = list(result.candidates)
        self._next_cursor = result.next_cursor
        self.table.setRowCount(len(self._candidates))
        for row, candidate in enumerate(self._candidates):
            preview = candidate.preview
            values = (
                preview.subject,
                preview.sender or "—",
                preview.order_id_candidate or "No detectado",
                str(sum(item.quantity for item in preview.items)),
                str(len(preview.attachments)),
            )
            for column, value in enumerate(values):
                self.table.setItem(row, column, QTableWidgetItem(value))
        self.detail_label.setText(
            f"{len(self._candidates)} candidatos nuevos; "
            f"{result.skipped_duplicates} duplicados omitidos."
        )
        self._selection_changed()

    def selected_candidate(self) -> GmailCandidate | None:
        row = self.table.currentRow()
        return self._candidates[row] if 0 <= row < len(self._candidates) else None

    def _selection_changed(self) -> None:
        candidate = self.selected_candidate()
        if candidate is None:
            self.import_button.setEnabled(False)
            return
        preview = candidate.preview
        products = (
            ", ".join(f"{item.quantity} × {item.name}" for item in preview.items)
            or "ninguno"
        )
        issues = "; ".join(preview.issues) or "sin observaciones"
        self.detail_label.setText(f"Productos: {products}. Revisión: {issues}.")
        valid = not any(not attachment.valid for attachment in preview.attachments)
        self.import_button.setEnabled(
            valid and (preview.can_commit or self.target_combo.currentData() is not None)
        )

    def commit_selected(self) -> None:
        candidate = self.selected_candidate()
        if candidate is None:
            return
        answer = QMessageBox.question(
            self,
            f"Confirmar correo {self._provider}",
            "¿Importar el correo seleccionado y sus PDF validados?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            self._service.commit(
                candidate,
                target_reference=self.target_combo.currentData(),
                confirmed=True,
            )
        except Exception as error:
            QMessageBox.critical(self, "No fue posible importar", str(error))
            return
        row = self.table.currentRow()
        self.table.removeRow(row)
        self._candidates.pop(row)
        self.refresh_orders()
        self.imported.emit()

    def disconnect_gmail(self) -> None:
        answer = QMessageBox.question(
            self,
            f"Desconectar {self._provider}",
            "¿Eliminar la sesión y sus tokens del almacén local?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        self._run_background(
            self._service.disconnect,
            self._disconnected,
            f"Desconectando {self._provider}…",
        )

    def _disconnected(self, _result: object) -> None:
        self._candidates.clear()
        self.table.setRowCount(0)
        self.status_label.setObjectName("warning")
        self.status_label.setText(
            f"{self._provider} desconectado; el token local fue eliminado."
        )
        self._repolish(self.status_label)

    def _run_background(
        self,
        operation: Callable[[], Any],
        on_success: Callable[[object], None],
        status: str,
    ) -> None:
        self.connect_button.setEnabled(False)
        self.sync_button.setEnabled(False)
        self.status_label.setText(status)
        thread = QThread(self)
        worker = _OperationWorker(operation)
        worker.moveToThread(thread)
        thread.started.connect(worker.run)
        worker.succeeded.connect(on_success)
        worker.failed.connect(self._operation_failed)
        worker.finished.connect(thread.quit)
        worker.finished.connect(worker.deleteLater)
        worker.finished.connect(lambda: self._workers.discard(worker))
        thread.finished.connect(lambda: self._thread_finished(thread))
        self._threads.add(thread)
        self._workers.add(worker)
        thread.start()

    @property
    def has_active_operations(self) -> bool:
        return bool(self._threads)

    def _operation_failed(self, message: str) -> None:
        self.status_label.setObjectName("error")
        self.status_label.setText(message)
        self._repolish(self.status_label)

    def _thread_finished(self, thread: QThread) -> None:
        self._threads.discard(thread)
        thread.deleteLater()
        self.connect_button.setEnabled(True)
        self.sync_button.setEnabled(True)

    @staticmethod
    def _repolish(widget: QWidget) -> None:
        widget.style().unpolish(widget)
        widget.style().polish(widget)

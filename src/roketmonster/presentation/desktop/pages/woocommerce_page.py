"""Configuración y sincronización confirmada de WooCommerce."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from PySide6.QtCore import QObject, QThread, Signal, Slot
from PySide6.QtWidgets import (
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

from roketmonster.modules.sales_channels.application.services import ChannelPreview
from roketmonster.modules.sales_channels.application.woocommerce_sync import (
    WooCommerceSyncService,
)


class _Worker(QObject):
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


class WooCommercePage(QWidget):
    imported = Signal()

    def __init__(self, service: WooCommerceSyncService):
        super().__init__()
        self._service = service
        self._preview: ChannelPreview | None = None
        self._next_cursor: str | None = None
        self._threads: set[QThread] = set()
        self._workers: set[_Worker] = set()
        self._build_ui()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(30, 26, 30, 24)
        layout.setSpacing(14)
        title = QLabel("Tienda WooCommerce")
        title.setObjectName("pageTitle")
        subtitle = QLabel(
            "Conexión REST v3 de solo lectura; revise hasta 50 pedidos antes de importarlos."
        )
        subtitle.setObjectName("pageSubtitle")
        layout.addWidget(title)
        layout.addWidget(subtitle)

        credentials = QHBoxLayout()
        self.site_url = QLineEdit()
        self.site_url.setPlaceholderText("https://mitienda.cl")
        self.consumer_key = QLineEdit()
        self.consumer_key.setPlaceholderText("Consumer Key (ck_...)")
        self.consumer_key.setEchoMode(QLineEdit.EchoMode.Password)
        self.consumer_secret = QLineEdit()
        self.consumer_secret.setPlaceholderText("Consumer Secret (cs_...)")
        self.consumer_secret.setEchoMode(QLineEdit.EchoMode.Password)
        save = QPushButton("Guardar conexión")
        save.setObjectName("primaryButton")
        save.clicked.connect(self.save_configuration)
        credentials.addWidget(self.site_url, 2)
        credentials.addWidget(self.consumer_key, 1)
        credentials.addWidget(self.consumer_secret, 1)
        credentials.addWidget(save)
        layout.addLayout(credentials)

        actions = QHBoxLayout()
        self.status_label = QLabel("Ingrese una URL HTTPS y claves WooCommerce de solo lectura.")
        self.status_label.setObjectName("warning")
        self.status_label.setWordWrap(True)
        actions.addWidget(self.status_label, 1)
        self.test_button = QPushButton("Probar conexión")
        self.test_button.setObjectName("secondaryButton")
        self.test_button.clicked.connect(self.test_connection)
        self.fetch_button = QPushButton("Previsualizar 50")
        self.fetch_button.setObjectName("secondaryButton")
        self.fetch_button.clicked.connect(self.fetch_orders)
        clear = QPushButton("Eliminar conexión")
        clear.setObjectName("secondaryButton")
        clear.clicked.connect(self.clear_configuration)
        actions.addWidget(self.test_button)
        actions.addWidget(self.fetch_button)
        actions.addWidget(clear)
        layout.addLayout(actions)

        self.table = QTableWidget(0, 7)
        self.table.setHorizontalHeaderLabels(
            ["Pedido", "Cliente", "Fecha", "Unidades", "Estado", "Total", "Resultado"]
        )
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.verticalHeader().setVisible(False)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        layout.addWidget(self.table, 1)

        footer = QHBoxLayout()
        self.summary_label = QLabel("Sin vista previa.")
        self.summary_label.setObjectName("pageSubtitle")
        footer.addWidget(self.summary_label, 1)
        self.import_button = QPushButton("Confirmar e importar")
        self.import_button.setObjectName("primaryButton")
        self.import_button.setEnabled(False)
        self.import_button.clicked.connect(self.commit_import)
        footer.addWidget(self.import_button)
        layout.addLayout(footer)

    def save_configuration(self) -> None:
        try:
            self._service.configure(
                self.site_url.text(),
                self.consumer_key.text(),
                self.consumer_secret.text(),
            )
        except Exception as error:
            QMessageBox.critical(self, "Configuración no válida", str(error))
            return
        self.consumer_key.clear()
        self.consumer_secret.clear()
        self.status_label.setObjectName("success")
        self.status_label.setText("Claves guardadas en el almacén seguro de Windows.")
        self._repolish(self.status_label)

    def test_connection(self) -> None:
        self._run_background(
            self._service.test_connection,
            self._connection_tested,
            "Probando acceso de solo lectura…",
        )

    def _connection_tested(self, result: object) -> None:
        connected = bool(getattr(result, "connected", False))
        self.status_label.setObjectName("success" if connected else "error")
        self.status_label.setText(str(getattr(result, "message", "Respuesta desconocida.")))
        self._repolish(self.status_label)

    def fetch_orders(self) -> None:
        self._run_background(
            lambda: self._service.preview(cursor=self._next_cursor),
            self._preview_loaded,
            "Consultando pedidos sin modificar la tienda…",
        )

    def _preview_loaded(self, result: object) -> None:
        if not isinstance(result, ChannelPreview):
            return
        self._preview = result
        self._next_cursor = result.next_cursor
        existing = set(result.existing_order_ids)
        self.table.setRowCount(len(result.orders))
        for row, order in enumerate(result.orders):
            values = (
                order.source_order_id,
                order.customer.name,
                order.placed_at.strftime("%d/%m/%Y %H:%M"),
                str(sum(item.quantity for item in order.items)),
                order.status.value,
                f"{order.currency} {order.grand_total:,.0f}".replace(",", "."),
                "Actualizar" if order.source_order_id in existing else "Nuevo",
            )
            for column, value in enumerate(values):
                self.table.setItem(row, column, QTableWidgetItem(value))
        self.summary_label.setText(
            f"{len(result.orders)} válidos · {len(existing)} existentes · "
            f"{len(result.issues)} omitidos con observaciones"
        )
        self.import_button.setEnabled(result.can_commit)

    def commit_import(self) -> None:
        if self._preview is None:
            return
        answer = QMessageBox.question(
            self,
            "Confirmar WooCommerce",
            f"¿Importar o actualizar {len(self._preview.orders)} pedidos revisados?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            self._service.commit(self._preview, confirmed=True)
        except Exception as error:
            QMessageBox.critical(self, "No fue posible importar", str(error))
            return
        self.status_label.setObjectName("success")
        self.status_label.setText("Pedidos WooCommerce importados correctamente.")
        self._repolish(self.status_label)
        self.import_button.setEnabled(False)
        self.imported.emit()

    def clear_configuration(self) -> None:
        answer = QMessageBox.question(
            self,
            "Eliminar conexión WooCommerce",
            "¿Eliminar la URL y ambas claves del almacén seguro?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        self._service.disconnect()
        self.site_url.clear()
        self.consumer_key.clear()
        self.consumer_secret.clear()
        self._preview = None
        self.table.setRowCount(0)
        self.import_button.setEnabled(False)
        self.status_label.setObjectName("warning")
        self.status_label.setText("Conexión WooCommerce eliminada.")
        self._repolish(self.status_label)

    def _run_background(
        self,
        operation: Callable[[], Any],
        success: Callable[[object], None],
        status: str,
    ) -> None:
        self.test_button.setEnabled(False)
        self.fetch_button.setEnabled(False)
        self.status_label.setText(status)
        thread = QThread(self)
        worker = _Worker(operation)
        worker.moveToThread(thread)
        thread.started.connect(worker.run)
        worker.succeeded.connect(success)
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
        self.test_button.setEnabled(True)
        self.fetch_button.setEnabled(True)

    @staticmethod
    def _repolish(widget: QWidget) -> None:
        widget.style().unpolish(widget)
        widget.style().polish(widget)

"""Autorización y previsualización de ventas Mercado Libre."""

from __future__ import annotations

import webbrowser
from collections.abc import Callable
from typing import Any

from PySide6.QtCore import QObject, QThread, Signal, Slot
from PySide6.QtWidgets import (
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from roketmonster.modules.sales_channels.application.mercadolibre_sync import (
    MercadoLibreSyncService,
)
from roketmonster.modules.sales_channels.application.services import ChannelPreview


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


class MercadoLibrePage(QWidget):
    imported = Signal()

    def __init__(self, service: MercadoLibreSyncService):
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
        title = QLabel("Ventas Mercado Libre")
        title.setObjectName("pageTitle")
        subtitle = QLabel(
            "OAuth de solo lectura: autorice al vendedor y revise hasta 50 ventas por lote."
        )
        subtitle.setObjectName("pageSubtitle")
        layout.addWidget(title)
        layout.addWidget(subtitle)

        config = QHBoxLayout()
        self.client_id = QLineEdit()
        self.client_id.setPlaceholderText("App ID")
        self.client_secret = QLineEdit()
        self.client_secret.setPlaceholderText("Secret Key")
        self.client_secret.setEchoMode(QLineEdit.EchoMode.Password)
        self.redirect_uri = QLineEdit()
        self.redirect_uri.setPlaceholderText("https://su-dominio.cl/callback")
        save = QPushButton("Guardar aplicación")
        save.setObjectName("primaryButton")
        save.clicked.connect(self.save_configuration)
        config.addWidget(self.client_id, 1)
        config.addWidget(self.client_secret, 1)
        config.addWidget(self.redirect_uri, 2)
        config.addWidget(save)
        layout.addLayout(config)

        actions = QHBoxLayout()
        self.status_label = QLabel(
            "Configure la misma Redirect URI HTTPS registrada en Mercado Libre Developers."
        )
        self.status_label.setObjectName("warning")
        self.status_label.setWordWrap(True)
        actions.addWidget(self.status_label, 1)
        authorize = QPushButton("Autorizar vendedor")
        authorize.setObjectName("primaryButton")
        authorize.clicked.connect(self.authorize)
        self.test_button = QPushButton("Probar conexión")
        self.test_button.setObjectName("secondaryButton")
        self.test_button.clicked.connect(self.test_connection)
        self.fetch_button = QPushButton("Previsualizar 50")
        self.fetch_button.setObjectName("secondaryButton")
        self.fetch_button.clicked.connect(self.fetch_orders)
        clear = QPushButton("Eliminar conexión")
        clear.setObjectName("secondaryButton")
        clear.clicked.connect(self.clear_configuration)
        actions.addWidget(authorize)
        actions.addWidget(self.test_button)
        actions.addWidget(self.fetch_button)
        actions.addWidget(clear)
        layout.addLayout(actions)

        self.table = QTableWidget(0, 8)
        self.table.setHorizontalHeaderLabels(
            ["Venta", "Comprador", "Fecha", "Unidades", "Estado", "Total", "PDF", "Resultado"]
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
                self.client_id.text(),
                self.client_secret.text(),
                self.redirect_uri.text(),
            )
        except Exception as error:
            QMessageBox.critical(self, "Configuración no válida", str(error))
            return
        self.client_secret.clear()
        self._set_status("Aplicación guardada en Windows. Ahora autorice al vendedor.", "success")

    def authorize(self) -> None:
        try:
            authorization_url = self._service.begin_authorization()
        except Exception as error:
            QMessageBox.critical(self, "No fue posible autorizar", str(error))
            return
        webbrowser.open(authorization_url)
        callback_url, accepted = QInputDialog.getMultiLineText(
            self,
            "Completar OAuth Mercado Libre",
            "Tras autorizar, copie y pegue aquí la URL HTTPS completa de retorno:",
        )
        if not accepted or not callback_url.strip():
            return
        self._run_background(
            lambda: self._service.complete_authorization(callback_url),
            self._authorized,
            "Intercambiando el código por tokens seguros…",
        )

    def _authorized(self, seller: object) -> None:
        self._set_status(f"Vendedor {seller} autorizado en modo lectura.", "success")

    def test_connection(self) -> None:
        self._run_background(
            self._service.test_connection,
            self._connection_tested,
            "Verificando identidad del vendedor…",
        )

    def _connection_tested(self, result: object) -> None:
        connected = bool(getattr(result, "connected", False))
        self._set_status(
            str(getattr(result, "message", "Respuesta desconocida.")),
            "success" if connected else "error",
        )

    def fetch_orders(self) -> None:
        self._run_background(
            lambda: self._service.preview(cursor=self._next_cursor),
            self._preview_loaded,
            "Consultando ventas y referencias de facturas…",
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
                str(len(order.documents)),
                "Actualizar" if order.source_order_id in existing else "Nuevo",
            )
            for column, value in enumerate(values):
                self.table.setItem(row, column, QTableWidgetItem(value))
        self.summary_label.setText(
            f"{len(result.orders)} válidas · {len(existing)} existentes · "
            f"{len(result.issues)} omitidas"
        )
        self.import_button.setEnabled(result.can_commit)

    def commit_import(self) -> None:
        if self._preview is None:
            return
        answer = QMessageBox.question(
            self,
            "Confirmar Mercado Libre",
            f"¿Importar o actualizar {len(self._preview.orders)} ventas revisadas?",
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
        self.import_button.setEnabled(False)
        self._set_status("Ventas Mercado Libre importadas correctamente.", "success")
        self.imported.emit()

    def clear_configuration(self) -> None:
        answer = QMessageBox.question(
            self,
            "Eliminar conexión Mercado Libre",
            "¿Eliminar credenciales de aplicación y tokens del almacén seguro?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        self._service.clear_configuration()
        self.client_id.clear()
        self.client_secret.clear()
        self.redirect_uri.clear()
        self.table.setRowCount(0)
        self._preview = None
        self.import_button.setEnabled(False)
        self._set_status("Conexión Mercado Libre eliminada.", "warning")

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
        worker.failed.connect(lambda message: self._set_status(message, "error"))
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

    def _thread_finished(self, thread: QThread) -> None:
        self._threads.discard(thread)
        thread.deleteLater()
        self.test_button.setEnabled(True)
        self.fetch_button.setEnabled(True)

    def _set_status(self, message: str, style: str) -> None:
        self.status_label.setObjectName(style)
        self.status_label.setText(message)
        self.status_label.style().unpolish(self.status_label)
        self.status_label.style().polish(self.status_label)

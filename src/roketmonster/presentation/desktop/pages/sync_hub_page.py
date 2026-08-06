"""Panel operativo consolidado para canales de venta."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from PySide6.QtCore import QObject, QThread, Signal, Slot
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from roketmonster.modules.onboarding.application.services import OnboardingService
from roketmonster.modules.onboarding.domain.models import OnboardingRoute, ReadinessState
from roketmonster.modules.sync_hub.application.services import SyncHubService
from roketmonster.modules.sync_hub.domain.models import (
    HubChannelResult,
    HubCommitResult,
    HubPreview,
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


class SyncHubPage(QWidget):
    imported = Signal()
    route_requested = Signal(str)

    def __init__(self, service: SyncHubService, onboarding: OnboardingService):
        super().__init__()
        self._service = service
        self._onboarding = onboarding
        self._routes: dict[str, OnboardingRoute] = {}
        self._preview: HubPreview | None = None
        self._threads: set[QThread] = set()
        self._workers: set[_Worker] = set()
        self._row_by_channel: dict[str, int] = {}
        self._build_ui()
        self.refresh_history()
        self.refresh_onboarding()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(30, 26, 30, 24)
        layout.setSpacing(14)
        title = QLabel("Inicio y configuración")
        title.setObjectName("pageTitle")
        subtitle = QLabel(
            "Elija cómo ingresar pedidos y avance con una ruta guiada y verificable."
        )
        subtitle.setObjectName("pageSubtitle")
        layout.addWidget(title)
        layout.addWidget(subtitle)

        starter = QFrame()
        starter.setObjectName("card")
        starter_layout = QVBoxLayout(starter)
        starter_layout.setContentsMargins(18, 14, 18, 14)
        starter_layout.setSpacing(8)
        starter_title = QLabel("1. Elija su primera fuente de pedidos")
        starter_title.setObjectName("sectionTitle")
        starter_layout.addWidget(starter_title)
        starter_actions = QHBoxLayout()
        self.route_combo = QComboBox()
        self.route_combo.currentIndexChanged.connect(self._route_changed)
        self.route_state = QLabel()
        self.route_state.setMinimumWidth(130)
        self.open_route_button = QPushButton("Abrir paso")
        self.open_route_button.setObjectName("primaryButton")
        self.open_route_button.clicked.connect(self.open_selected_route)
        starter_actions.addWidget(self.route_combo, 2)
        starter_actions.addWidget(self.route_state)
        starter_actions.addWidget(self.open_route_button)
        starter_layout.addLayout(starter_actions)
        self.route_guidance = QLabel()
        self.route_guidance.setObjectName("pageSubtitle")
        self.route_guidance.setWordWrap(True)
        starter_layout.addWidget(self.route_guidance)
        layout.addWidget(starter)

        channels_title = QLabel("2. Diagnóstico de tiendas conectadas")
        channels_title.setObjectName("sectionTitle")
        layout.addWidget(channels_title)

        actions = QHBoxLayout()
        self.status_label = QLabel("La bitácora conserva el último resultado de cada canal.")
        self.status_label.setObjectName("pageSubtitle")
        self.status_label.setWordWrap(True)
        actions.addWidget(self.status_label, 1)
        self.check_button = QPushButton("Verificar conexiones")
        self.check_button.setObjectName("secondaryButton")
        self.check_button.clicked.connect(self.check_all)
        self.preview_button = QPushButton("Previsualizar novedades")
        self.preview_button.setObjectName("primaryButton")
        self.preview_button.clicked.connect(self.preview_all)
        actions.addWidget(self.check_button)
        actions.addWidget(self.preview_button)
        layout.addLayout(actions)

        self.table = QTableWidget(0, 7)
        self.table.setHorizontalHeaderLabels(
            ["Canal", "Estado", "Última ejecución", "Nuevos", "Existentes", "Avisos", "Detalle"]
        )
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.verticalHeader().setVisible(False)
        self.table.horizontalHeader().setSectionResizeMode(6, QHeaderView.ResizeMode.Stretch)
        self.table.setRowCount(len(self._service.channel_names))
        for row, channel_name in enumerate(self._service.channel_names):
            self._row_by_channel[channel_name] = row
            self.table.setItem(row, 0, QTableWidgetItem(channel_name))
            for column in range(1, 7):
                self.table.setItem(row, column, QTableWidgetItem("—"))
        layout.addWidget(self.table, 1)

        footer = QHBoxLayout()
        self.summary_label = QLabel("Sin vista previa consolidada.")
        self.summary_label.setObjectName("pageSubtitle")
        footer.addWidget(self.summary_label, 1)
        self.import_button = QPushButton("Confirmar todos")
        self.import_button.setObjectName("primaryButton")
        self.import_button.setEnabled(False)
        self.import_button.clicked.connect(self.commit_all)
        footer.addWidget(self.import_button)
        layout.addLayout(footer)

    def refresh_history(self) -> None:
        latest = self._service.latest_runs()
        for channel_name, run in latest.items():
            row = self._row_by_channel.get(channel_name)
            if row is None:
                continue
            values = (
                run.status.value,
                run.occurred_at.strftime("%d/%m/%Y %H:%M"),
                str(run.new_count),
                str(run.existing_count),
                str(run.issue_count),
                run.message,
            )
            for column, value in enumerate(values, start=1):
                self.table.setItem(row, column, QTableWidgetItem(value))

    def refresh_onboarding(self) -> None:
        selected_key = self.route_combo.currentData()
        snapshot = self._onboarding.snapshot()
        self._routes = {route.key: route for route in snapshot.routes}
        self.route_combo.blockSignals(True)
        self.route_combo.clear()
        for route in snapshot.routes:
            self.route_combo.addItem(
                f"{route.name} · {route.state.value}",
                route.key,
            )
        if selected_key in self._routes:
            self.route_combo.setCurrentIndex(self.route_combo.findData(selected_key))
        self.route_combo.blockSignals(False)
        self._route_changed()

    def _route_changed(self, _index: int = -1) -> None:
        route = self._routes.get(str(self.route_combo.currentData()))
        if route is None:
            self.open_route_button.setEnabled(False)
            return
        style = {
            ReadinessState.READY: "success",
            ReadinessState.ACTION_REQUIRED: "warning",
            ReadinessState.UNVERIFIED: "pageSubtitle",
        }[route.state]
        self.route_state.setObjectName(style)
        self.route_state.setText(route.state.value)
        self.route_state.style().unpolish(self.route_state)
        self.route_state.style().polish(self.route_state)
        self.route_guidance.setText(route.guidance)
        self.open_route_button.setText(route.action_label)
        self.open_route_button.setEnabled(True)

    def open_selected_route(self) -> None:
        key = self.route_combo.currentData()
        if isinstance(key, str) and key in self._routes:
            self.route_requested.emit(key)

    def check_all(self) -> None:
        self._run_background(
            self._service.check_all,
            self._checks_loaded,
            "Verificando cinco canales en paralelo…",
        )

    def _checks_loaded(self, value: object) -> None:
        if not isinstance(value, list):
            return
        connected = 0
        for result in value:
            if not isinstance(result, HubChannelResult):
                continue
            connected += int(bool(result.connected))
            row = self._row_by_channel[result.channel_name]
            state = "conectado" if result.connected else "sin conexión"
            self.table.setItem(row, 1, QTableWidgetItem(state))
            self.table.setItem(row, 6, QTableWidgetItem(result.message))
        self.refresh_history()
        self.refresh_onboarding()
        self._set_status(f"{connected} de {len(self._service.channel_names)} canales conectados.")

    def preview_all(self) -> None:
        self._preview = None
        self.import_button.setEnabled(False)
        self._run_background(
            self._service.preview_all,
            self._preview_loaded,
            "Preparando vistas previas sin modificar las tiendas…",
        )

    def _preview_loaded(self, value: object) -> None:
        if not isinstance(value, HubPreview):
            return
        self._preview = value
        for channel in value.channels:
            row = self._row_by_channel[channel.channel_name]
            preview = channel.preview
            if preview is None:
                values = ("error", "0", "0", "0", channel.message)
            else:
                values = (
                    "revisado",
                    str(channel.new_count),
                    str(len(preview.existing_order_ids)),
                    str(len(preview.issues)),
                    channel.message,
                )
            self.table.setItem(row, 1, QTableWidgetItem(values[0]))
            self.table.setItem(row, 3, QTableWidgetItem(values[1]))
            self.table.setItem(row, 4, QTableWidgetItem(values[2]))
            self.table.setItem(row, 5, QTableWidgetItem(values[3]))
            self.table.setItem(row, 6, QTableWidgetItem(values[4]))
        self.refresh_history()
        self.refresh_onboarding()
        self.summary_label.setText(
            f"{value.order_count} revisados · {value.new_count} nuevos · "
            f"{sum(1 for item in value.channels if item.preview is None)} canales con error"
        )
        self.import_button.setEnabled(value.can_commit)
        self._set_status("Vista previa consolidada lista para revisión.")

    def commit_all(self) -> None:
        if self._preview is None:
            return
        answer = QMessageBox.question(
            self,
            "Confirmar importación multicanal",
            f"¿Importar o actualizar {self._preview.order_count} pedidos revisados?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        preview = self._preview
        self._run_background(
            lambda: self._service.commit(preview, confirmed=True),
            self._commit_finished,
            "Guardando pedidos confirmados…",
        )

    def _commit_finished(self, value: object) -> None:
        if not isinstance(value, HubCommitResult):
            return
        self.import_button.setEnabled(False)
        self.refresh_history()
        if value.failed_channels:
            failed = ", ".join(value.failed_channels)
            self._set_status(
                f"Se guardaron {value.imported_count}; fallaron: {failed}.",
                "warning",
            )
        else:
            self._set_status(f"{value.imported_count} pedidos guardados correctamente.", "success")
        if value.imported_count:
            self.imported.emit()

    def _run_background(
        self,
        operation: Callable[[], Any],
        success: Callable[[object], None],
        status: str,
    ) -> None:
        self.check_button.setEnabled(False)
        self.preview_button.setEnabled(False)
        self.import_button.setEnabled(False)
        self._set_status(status)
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
        self.check_button.setEnabled(True)
        self.preview_button.setEnabled(True)

    def _set_status(self, message: str, style: str = "pageSubtitle") -> None:
        self.status_label.setObjectName(style)
        self.status_label.setText(message)
        self.status_label.style().unpolish(self.status_label)
        self.status_label.style().polish(self.status_label)

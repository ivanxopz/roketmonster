"""Asistente visual para importar pedidos tabulares."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QObject, Qt, QThread, Signal, Slot
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QTableWidget,
    QTableWidgetItem,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from roketmonster.modules.imports.application.services import OrderImportService
from roketmonster.modules.imports.domain.models import ImportField, ImportValidation

FIELD_NAMES = {
    ImportField.ORDER_ID: "Identificador del pedido *",
    ImportField.PLACED_AT: "Fecha del pedido *",
    ImportField.CUSTOMER_NAME: "Nombre del cliente *",
    ImportField.CUSTOMER_EMAIL: "Correo",
    ImportField.CUSTOMER_PHONE: "Teléfono",
    ImportField.PRODUCT_NAME: "Producto *",
    ImportField.SKU: "SKU",
    ImportField.QUANTITY: "Cantidad *",
    ImportField.UNIT_PRICE: "Precio unitario",
    ImportField.LINE_TOTAL: "Total de línea",
    ImportField.CURRENCY: "Moneda",
    ImportField.STATUS: "Estado",
    ImportField.STORE_ID: "Tienda",
    ImportField.NOTES: "Notas",
}


class _ImportWorker(QObject):
    succeeded = Signal(object)
    failed = Signal(str)
    finished = Signal()

    def __init__(self, service: OrderImportService, validation: ImportValidation):
        super().__init__()
        self._service = service
        self._validation = validation

    @Slot()
    def run(self) -> None:
        try:
            self.succeeded.emit(self._service.commit(self._validation, confirmed=True))
        except Exception as error:
            self.failed.emit(str(error))
        finally:
            self.finished.emit()


class ImportPage(QWidget):
    imported = Signal()
    operation_finished = Signal()

    def __init__(self, service: OrderImportService):
        super().__init__()
        self._service = service
        self._path: Path | None = None
        self._validation: ImportValidation | None = None
        self._mapping_inputs: dict[ImportField, QComboBox] = {}
        self._threads: set[QThread] = set()
        self._workers: set[_ImportWorker] = set()
        self._build_ui()

    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        content = QWidget()
        layout = QVBoxLayout(content)
        layout.setContentsMargins(28, 24, 28, 24)
        layout.setSpacing(16)

        title = QLabel("Importar pedidos")
        title.setObjectName("pageTitle")
        subtitle = QLabel("Revisa y valida el archivo antes de guardar cualquier dato.")
        subtitle.setObjectName("pageSubtitle")
        layout.addWidget(title)
        layout.addWidget(subtitle)

        file_card = QFrame()
        file_card.setObjectName("card")
        file_layout = QVBoxLayout(file_card)
        file_layout.setContentsMargins(18, 16, 18, 16)
        section = QLabel("1. Descarga o carga tus pedidos")
        section.setObjectName("sectionTitle")
        file_layout.addWidget(section)
        template_help = QLabel(
            "Recomendado: completa nuestra plantilla para que ROKETMONSTER reconozca "
            "todo automáticamente. Cada fila corresponde a un producto vendido."
        )
        template_help.setWordWrap(True)
        template_help.setObjectName("pageSubtitle")
        file_layout.addWidget(template_help)
        template_row = QHBoxLayout()
        self.template_button = QPushButton("Descargar plantilla Excel")
        self.template_button.setObjectName("secondaryButton")
        self.template_button.clicked.connect(self._download_template)
        template_row.addWidget(self.template_button)
        template_row.addStretch()
        file_layout.addLayout(template_row)
        self.drop_hint = QLabel(
            "ARRASTRA AQUÍ UN ARCHIVO CSV O XLSX\n"
            "También puedes soltarlo en cualquier parte de ROKETMONSTER"
        )
        self.drop_hint.setObjectName("dropZone")
        self.drop_hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.drop_hint.setMinimumHeight(72)
        file_layout.addWidget(self.drop_hint)
        file_row = QHBoxLayout()
        self.path_input = QLineEdit()
        self.path_input.setReadOnly(True)
        self.path_input.setPlaceholderText("Ningún archivo seleccionado")
        self.select_button = QPushButton("Elegir archivo")
        self.select_button.setObjectName("primaryButton")
        self.select_button.clicked.connect(self._choose_file)
        file_row.addWidget(self.path_input, 1)
        file_row.addWidget(self.select_button)
        file_layout.addLayout(file_row)
        self.file_summary = QLabel("")
        self.file_summary.setObjectName("pageSubtitle")
        file_layout.addWidget(self.file_summary)
        layout.addWidget(file_card)

        preview_card = QFrame()
        preview_card.setObjectName("card")
        preview_layout = QVBoxLayout(preview_card)
        preview_layout.setContentsMargins(18, 16, 18, 16)
        preview_title = QLabel("2. Vista previa")
        preview_title.setObjectName("sectionTitle")
        preview_layout.addWidget(preview_title)
        self.preview_table = QTableWidget(0, 0)
        self.preview_table.setMinimumHeight(190)
        self.preview_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.preview_table.setAlternatingRowColors(True)
        self.preview_table.verticalHeader().setVisible(False)
        preview_layout.addWidget(self.preview_table)
        layout.addWidget(preview_card)

        self.mapping_card = QFrame()
        self.mapping_card.setObjectName("card")
        mapping_layout = QVBoxLayout(self.mapping_card)
        mapping_layout.setContentsMargins(18, 16, 18, 16)
        mapping_title = QLabel("3. Revisión automática de columnas")
        mapping_title.setObjectName("sectionTitle")
        mapping_layout.addWidget(mapping_title)
        self.mapping_status = QLabel(
            "Carga un archivo y ROKETMONSTER identificará sus columnas automáticamente."
        )
        self.mapping_status.setWordWrap(True)
        self.mapping_status.setObjectName("pageSubtitle")
        mapping_layout.addWidget(self.mapping_status)
        self.advanced_button = QToolButton()
        self.advanced_button.setText("Configurar columnas manualmente")
        self.advanced_button.setCheckable(True)
        self.advanced_button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.advanced_button.setArrowType(Qt.ArrowType.RightArrow)
        self.advanced_button.toggled.connect(self._toggle_advanced_mapping)
        mapping_layout.addWidget(self.advanced_button, alignment=Qt.AlignmentFlag.AlignLeft)
        self.mapping_panel = QWidget()
        advanced_layout = QVBoxLayout(self.mapping_panel)
        advanced_layout.setContentsMargins(0, 8, 0, 0)
        mapping_help = QLabel(
            "Solo necesitas esto si tu archivo usa nombres diferentes. Elige qué columna "
            "contiene cada dato; los campos con * son obligatorios."
        )
        mapping_help.setWordWrap(True)
        mapping_help.setObjectName("pageSubtitle")
        advanced_layout.addWidget(mapping_help)
        grid = QGridLayout()
        grid.setHorizontalSpacing(18)
        grid.setVerticalSpacing(8)
        grid.setColumnStretch(1, 1)
        grid.setColumnStretch(3, 1)
        for index, field_name in enumerate(ImportField):
            column_group = index % 2
            row = index // 2
            label = QLabel(FIELD_NAMES[field_name])
            label.setWordWrap(True)
            label.setMaximumWidth(175)
            combo = QComboBox()
            combo.setMaximumWidth(190)
            combo.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            combo.addItem("No utilizar", None)
            combo.currentIndexChanged.connect(self._mapping_changed)
            self._mapping_inputs[field_name] = combo
            grid.addWidget(label, row, column_group * 2)
            grid.addWidget(combo, row, column_group * 2 + 1)
        advanced_layout.addLayout(grid)
        self.mapping_panel.setVisible(False)
        mapping_layout.addWidget(self.mapping_panel)
        layout.addWidget(self.mapping_card)

        action_card = QFrame()
        action_card.setObjectName("card")
        action_layout = QVBoxLayout(action_card)
        action_layout.setContentsMargins(18, 16, 18, 16)
        action_title = QLabel("4. Validar y confirmar")
        action_title.setObjectName("sectionTitle")
        action_layout.addWidget(action_title)
        self.result_label = QLabel("Selecciona un archivo para comenzar.")
        self.result_label.setWordWrap(True)
        self.result_label.setObjectName("warning")
        action_layout.addWidget(self.result_label)
        self.import_progress = QProgressBar()
        self.import_progress.setRange(0, 0)
        self.import_progress.setTextVisible(False)
        self.import_progress.setVisible(False)
        action_layout.addWidget(self.import_progress)
        buttons = QHBoxLayout()
        buttons.addStretch()
        self.validate_button = QPushButton("Revisar nuevamente")
        self.validate_button.setObjectName("secondaryButton")
        self.validate_button.setEnabled(False)
        self.validate_button.clicked.connect(self.validate_file)
        self.import_button = QPushButton("Confirmar importación")
        self.import_button.setObjectName("primaryButton")
        self.import_button.setEnabled(False)
        self.import_button.clicked.connect(self.commit_import)
        buttons.addWidget(self.validate_button)
        buttons.addWidget(self.import_button)
        action_layout.addLayout(buttons)
        layout.addWidget(action_card)
        layout.addStretch()
        scroll.setWidget(content)
        outer.addWidget(scroll)

    def _choose_file(self) -> None:
        file_name, _ = QFileDialog.getOpenFileName(
            self,
            "Seleccionar pedidos",
            "",
            "Pedidos (*.csv *.xlsx)",
        )
        if file_name:
            self.load_file(Path(file_name))

    def _download_template(self) -> None:
        file_name, _ = QFileDialog.getSaveFileName(
            self,
            "Guardar plantilla de pedidos",
            "Plantilla-pedidos-ROKETMONSTER.xlsx",
            "Excel (*.xlsx)",
        )
        if not file_name:
            return
        try:
            saved_path = self._service.create_template(Path(file_name))
        except Exception as error:
            QMessageBox.critical(self, "No se pudo crear la plantilla", str(error))
            return
        QMessageBox.information(
            self,
            "Plantilla descargada",
            f"Plantilla guardada en:\n{saved_path}\n\nComplétala y arrástrala a ROKETMONSTER.",
        )

    def load_file(self, path: Path) -> None:
        try:
            preview = self._service.preview(path)
        except Exception as error:
            self._show_result(str(error), "error")
            self.validate_button.setEnabled(False)
            self.import_button.setEnabled(False)
            return
        self._path = path
        self._validation = None
        self.path_input.setText(str(path))
        self.drop_hint.setText(f"Archivo cargado: {path.name}")
        self.file_summary.setText(
            f"{preview.row_count} filas · {len(preview.headers)} columnas · "
            "muestra de hasta 5 filas"
        )
        self._populate_preview(preview.headers, preview.sample_rows)
        self._populate_mapping(preview.headers, preview.suggested_mapping)
        self.validate_button.setEnabled(True)
        self.import_button.setEnabled(False)
        self.mapping_status.setText(
            "Columnas reconocidas. Revisaremos el archivo automáticamente; "
            "no necesitas configurar nada."
        )
        self.validate_file()

    def _populate_preview(
        self,
        headers: list[str],
        sample_rows: list[dict[str, str | int | float | None]],
    ) -> None:
        self.preview_table.setColumnCount(len(headers))
        self.preview_table.setHorizontalHeaderLabels(headers)
        self.preview_table.setRowCount(len(sample_rows))
        for row_index, row in enumerate(sample_rows):
            for column_index, header in enumerate(headers):
                value = row.get(header)
                self.preview_table.setItem(
                    row_index,
                    column_index,
                    QTableWidgetItem("" if value is None else str(value)),
                )
        self.preview_table.horizontalHeader().setSectionResizeMode(
            QHeaderView.ResizeMode.ResizeToContents
        )

    def _populate_mapping(
        self,
        headers: list[str],
        suggested_mapping: dict[ImportField, str],
    ) -> None:
        for field_name, combo in self._mapping_inputs.items():
            combo.blockSignals(True)
            combo.clear()
            combo.addItem("No utilizar", None)
            for header in headers:
                combo.addItem(header, header)
            suggestion = suggested_mapping.get(field_name)
            combo.setCurrentIndex(combo.findData(suggestion) if suggestion else 0)
            combo.blockSignals(False)

    def _mapping_changed(self) -> None:
        changed_combo = self.sender()
        if isinstance(changed_combo, QComboBox) and changed_combo.currentData() is not None:
            selected_header = changed_combo.currentData()
            for combo in self._mapping_inputs.values():
                if combo is not changed_combo and combo.currentData() == selected_header:
                    combo.blockSignals(True)
                    combo.setCurrentIndex(0)
                    combo.blockSignals(False)
        self._validation = None
        self.import_button.setEnabled(False)
        if self._path:
            self._show_result(
                "Cambiaste la asignación de columnas. Presiona Revisar nuevamente.", "warning"
            )

    def _toggle_advanced_mapping(self, visible: bool) -> None:
        self.mapping_panel.setVisible(visible)
        self.advanced_button.setArrowType(
            Qt.ArrowType.DownArrow if visible else Qt.ArrowType.RightArrow
        )

    def _show_advanced_mapping(self) -> None:
        self.advanced_button.setChecked(True)

    def current_mapping(self) -> dict[ImportField, str]:
        return {
            field_name: str(combo.currentData())
            for field_name, combo in self._mapping_inputs.items()
            if combo.currentData() is not None
        }

    def validate_file(self) -> None:
        if self._path is None:
            return
        try:
            validation = self._service.validate(self._path, mapping=self.current_mapping())
        except Exception as error:
            self._show_result(str(error), "error")
            self.import_button.setEnabled(False)
            return
        self._validation = validation
        if validation.issues:
            details = "\n".join(
                f"Fila {issue.row_number}: {issue.message}" if issue.row_number else issue.message
                for issue in validation.issues[:8]
            )
            self._show_result(details, "error")
            if any(issue.row_number is None for issue in validation.issues):
                self.mapping_status.setText(
                    "No pudimos reconocer todas las columnas. Revisa únicamente los campos "
                    "marcados con * en la configuración manual."
                )
                self._show_advanced_mapping()
            self.import_button.setEnabled(False)
            return
        duplicate_text = ""
        if validation.existing_order_ids:
            duplicate_text = (
                f" · {len(validation.existing_order_ids)} ya existen y serán actualizados"
            )
        self._show_result(
            f"Validación correcta: {len(validation.orders)} pedidos preparados{duplicate_text}.",
            "success",
        )
        self.import_button.setEnabled(True)

    def commit_import(self) -> None:
        if self._validation is None or not self._validation.is_valid:
            return
        answer = QMessageBox.question(
            self,
            "Confirmar importación",
            f"¿Guardar {len(self._validation.orders)} pedidos?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        self._set_busy(True)
        self._show_result(
            f"Guardando {len(self._validation.orders)} pedidos. "
            "ROKETMONSTER seguirá respondiendo mientras termina.",
            "warning",
        )
        thread = QThread(self)
        worker = _ImportWorker(self._service, self._validation)
        worker.moveToThread(thread)
        thread.started.connect(worker.run)
        worker.succeeded.connect(self._import_succeeded)
        worker.failed.connect(self._import_failed)
        worker.finished.connect(thread.quit)
        worker.finished.connect(worker.deleteLater)
        worker.finished.connect(lambda: self._workers.discard(worker))
        thread.finished.connect(lambda: self._thread_finished(thread))
        self._threads.add(thread)
        self._workers.add(worker)
        thread.start()

    def _import_succeeded(self, result: object) -> None:
        identifiers = result if isinstance(result, list) else []
        self._validation = None
        self.import_button.setEnabled(False)
        self._show_result(
            f"Importación terminada: {len(identifiers)} pedidos guardados.",
            "success",
        )
        self.imported.emit()

    def _import_failed(self, message: str) -> None:
        self._show_result(f"No se guardó ningún pedido: {message}", "error")
        self.import_button.setEnabled(True)

    def _thread_finished(self, thread: QThread) -> None:
        self._threads.discard(thread)
        thread.deleteLater()
        self._set_busy(False)
        self.operation_finished.emit()

    def _set_busy(self, busy: bool) -> None:
        self.import_progress.setVisible(busy)
        self.import_button.setText("Importando…" if busy else "Confirmar importación")
        self.import_button.setEnabled(not busy and self._validation is not None)
        self.validate_button.setEnabled(not busy and self._path is not None)
        self.select_button.setEnabled(not busy)
        self.template_button.setEnabled(not busy)
        self.advanced_button.setEnabled(not busy)

    @property
    def has_active_operations(self) -> bool:
        return bool(self._threads)

    def _show_result(self, message: str, state: str) -> None:
        self.result_label.setText(message)
        self.result_label.setObjectName(state)
        self.result_label.style().unpolish(self.result_label)
        self.result_label.style().polish(self.result_label)

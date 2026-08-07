"""Asistente visual para importar pedidos tabulares."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, Signal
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
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QTableWidget,
    QTableWidgetItem,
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


class ImportPage(QWidget):
    imported = Signal()

    def __init__(self, service: OrderImportService):
        super().__init__()
        self._service = service
        self._path: Path | None = None
        self._validation: ImportValidation | None = None
        self._mapping_inputs: dict[ImportField, QComboBox] = {}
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
        section = QLabel("1. Selecciona un archivo CSV o XLSX")
        section.setObjectName("sectionTitle")
        file_layout.addWidget(section)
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
        select_button = QPushButton("Elegir archivo")
        select_button.setObjectName("primaryButton")
        select_button.clicked.connect(self._choose_file)
        file_row.addWidget(self.path_input, 1)
        file_row.addWidget(select_button)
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

        mapping_card = QFrame()
        mapping_card.setObjectName("card")
        mapping_layout = QVBoxLayout(mapping_card)
        mapping_layout.setContentsMargins(18, 16, 18, 16)
        mapping_title = QLabel("3. Asigna las columnas")
        mapping_title.setObjectName("sectionTitle")
        mapping_layout.addWidget(mapping_title)
        mapping_help = QLabel(
            "ROKETMONSTER propone equivalencias. Los campos con * son obligatorios; "
            "también debes indicar precio unitario o total de línea."
        )
        mapping_help.setWordWrap(True)
        mapping_help.setObjectName("pageSubtitle")
        mapping_layout.addWidget(mapping_help)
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
        mapping_layout.addLayout(grid)
        layout.addWidget(mapping_card)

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
        buttons = QHBoxLayout()
        buttons.addStretch()
        self.validate_button = QPushButton("Validar archivo")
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
        self._show_result("Vista previa lista. Revisa las equivalencias y valida.", "warning")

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
        self._validation = None
        self.import_button.setEnabled(False)
        if self._path:
            self._show_result("El mapeo cambió. Valida nuevamente.", "warning")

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
                f"Fila {issue.row_number}: {issue.message}"
                if issue.row_number
                else issue.message
                for issue in validation.issues[:8]
            )
            self._show_result(details, "error")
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
        try:
            identifiers = self._service.commit(self._validation, confirmed=True)
        except Exception as error:
            self._show_result(str(error), "error")
            return
        self.import_button.setEnabled(False)
        self._show_result(
            f"Importación terminada: {len(identifiers)} pedidos guardados.",
            "success",
        )
        self.imported.emit()

    def _show_result(self, message: str, state: str) -> None:
        self.result_label.setText(message)
        self.result_label.setObjectName(state)
        self.result_label.style().unpolish(self.result_label)
        self.result_label.style().polish(self.result_label)

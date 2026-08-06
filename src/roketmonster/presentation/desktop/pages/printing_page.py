"""Vista previa, exportación e impresión de documentos de pedidos."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtPdf import QPdfDocument
from PySide6.QtPdfWidgets import QPdfView
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from roketmonster.modules.orders.application.services import (
    OrderManagementService,
    OrderReference,
)
from roketmonster.modules.printing.application.services import PrintingService
from roketmonster.modules.printing.domain.models import (
    DocumentKind,
    DocumentPreview,
    PrintJobStatus,
)

DOCUMENT_NAMES = {
    DocumentKind.ORDER_SHEET: "Ficha interna de pedido",
    DocumentKind.PICKING_LIST: "Lista de preparación (picking)",
    DocumentKind.DISPATCH_LIST: "Lista de despacho",
    DocumentKind.EXTERNAL_PDF: "PDF externo ya emitido",
}

JOB_STATUS_NAMES = {
    PrintJobStatus.PREVIEWED: "Previsualizado",
    PrintJobStatus.EXPORTED: "Exportado",
    PrintJobStatus.PRINTED: "Impreso",
    PrintJobStatus.FAILED: "Fallido",
}


class PrintingPage(QWidget):
    def __init__(
        self,
        service: PrintingService,
        orders: OrderManagementService,
    ):
        super().__init__()
        self._service = service
        self._orders = orders
        self._preview: DocumentPreview | None = None
        self._pdf_document = QPdfDocument(self)
        self._build_ui()
        self.refresh()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 24, 28, 24)
        layout.setSpacing(14)

        title = QLabel("Impresión")
        title.setObjectName("pageTitle")
        subtitle = QLabel(
            "Genera documentos internos o imprime un PDF existente después de revisarlo."
        )
        subtitle.setObjectName("pageSubtitle")
        layout.addWidget(title)
        layout.addWidget(subtitle)

        controls = QFrame()
        controls.setObjectName("card")
        controls_layout = QVBoxLayout(controls)
        controls_layout.setContentsMargins(16, 14, 16, 14)
        selector_row = QHBoxLayout()
        self.order_combo = QComboBox()
        self.order_combo.setMinimumWidth(240)
        self.kind_combo = QComboBox()
        for kind in (
            DocumentKind.ORDER_SHEET,
            DocumentKind.PICKING_LIST,
            DocumentKind.DISPATCH_LIST,
        ):
            self.kind_combo.addItem(DOCUMENT_NAMES[kind], kind.value)
        preview_button = QPushButton("Generar vista previa")
        preview_button.setObjectName("primaryButton")
        preview_button.clicked.connect(self.generate_preview)
        external_button = QPushButton("Abrir PDF existente")
        external_button.setObjectName("secondaryButton")
        external_button.clicked.connect(self.open_external_pdf)
        selector_row.addWidget(QLabel("Pedido"))
        selector_row.addWidget(self.order_combo, 1)
        selector_row.addWidget(QLabel("Documento"))
        selector_row.addWidget(self.kind_combo)
        selector_row.addWidget(preview_button)
        selector_row.addWidget(external_button)
        controls_layout.addLayout(selector_row)

        action_row = QHBoxLayout()
        self.printer_combo = QComboBox()
        self.printer_combo.setMinimumWidth(220)
        self.printer_combo.setPlaceholderText("Sin detectar")
        self.printer_combo.setEnabled(False)
        reload_printers = QPushButton("Detectar impresoras locales")
        reload_printers.setObjectName("secondaryButton")
        reload_printers.clicked.connect(self.refresh_printers)
        self.copies = QSpinBox()
        self.copies.setRange(1, 10)
        self.export_button = QPushButton("Exportar PDF")
        self.export_button.setObjectName("secondaryButton")
        self.export_button.setEnabled(False)
        self.export_button.clicked.connect(self.export_pdf)
        self.print_button = QPushButton("Imprimir")
        self.print_button.setObjectName("primaryButton")
        self.print_button.setEnabled(False)
        self.print_button.clicked.connect(self.print_pdf)
        action_row.addWidget(QLabel("Impresora de este equipo"))
        action_row.addWidget(self.printer_combo, 1)
        action_row.addWidget(reload_printers)
        action_row.addWidget(QLabel("Copias"))
        action_row.addWidget(self.copies)
        action_row.addStretch()
        action_row.addWidget(self.export_button)
        action_row.addWidget(self.print_button)
        controls_layout.addLayout(action_row)
        printer_note = QLabel(
            "Los nombres se consultan desde Windows solo al presionar Detectar; "
            "no vienen incluidos en ROKETMONSTER ni se envían a internet."
        )
        printer_note.setObjectName("pageSubtitle")
        printer_note.setWordWrap(True)
        controls_layout.addWidget(printer_note)
        self.result_label = QLabel("Selecciona un pedido y genera una vista previa.")
        self.result_label.setWordWrap(True)
        self.result_label.setObjectName("warning")
        controls_layout.addWidget(self.result_label)
        layout.addWidget(controls)

        content = QHBoxLayout()
        preview_card = QFrame()
        preview_card.setObjectName("card")
        preview_layout = QVBoxLayout(preview_card)
        preview_title = QLabel("Vista previa obligatoria")
        preview_title.setObjectName("sectionTitle")
        preview_layout.addWidget(preview_title)
        self.pdf_view = QPdfView()
        self.pdf_view.setDocument(self._pdf_document)
        self.pdf_view.setPageMode(QPdfView.PageMode.MultiPage)
        self.pdf_view.setZoomMode(QPdfView.ZoomMode.FitToWidth)
        self.pdf_view.setMinimumHeight(380)
        preview_layout.addWidget(self.pdf_view, 1)
        content.addWidget(preview_card, 3)

        history_card = QFrame()
        history_card.setObjectName("card")
        history_layout = QVBoxLayout(history_card)
        history_title = QLabel("Historial reciente")
        history_title.setObjectName("sectionTitle")
        history_layout.addWidget(history_title)
        self.history_table = QTableWidget(0, 4)
        self.history_table.setHorizontalHeaderLabels(
            ["Fecha", "Pedido", "Documento", "Resultado"]
        )
        self.history_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.history_table.verticalHeader().setVisible(False)
        self.history_table.horizontalHeader().setSectionResizeMode(
            1, QHeaderView.ResizeMode.Stretch
        )
        history_layout.addWidget(self.history_table)
        content.addWidget(history_card, 2)
        layout.addLayout(content, 1)

        fiscal_note = QLabel(
            "ROKETMONSTER no emite documentos tributarios. Los PDFs externos deben haber sido "
            "emitidos previamente por la plataforma de venta, el SII o un proveedor autorizado."
        )
        fiscal_note.setWordWrap(True)
        fiscal_note.setObjectName("pageSubtitle")
        layout.addWidget(fiscal_note)

    def refresh(self) -> None:
        current = self.order_combo.currentData()
        self.order_combo.clear()
        for order in self._orders.search(limit=1000):
            reference = [order.source, order.source_order_id, order.store_id]
            self.order_combo.addItem(
                f"{order.source_order_id} · {order.customer.name}",
                reference,
            )
        if current is not None:
            index = self.order_combo.findData(current)
            if index >= 0:
                self.order_combo.setCurrentIndex(index)
        self.refresh_history()

    def refresh_printers(self) -> None:
        current = self.printer_combo.currentText()
        printers = self._service.available_printers()
        self.printer_combo.clear()
        self.printer_combo.addItems(printers)
        self.printer_combo.setEnabled(bool(printers))
        index = self.printer_combo.findText(current)
        if index >= 0:
            self.printer_combo.setCurrentIndex(index)
        elif printers:
            self.printer_combo.setCurrentIndex(0)
        self.print_button.setEnabled(
            self._preview is not None and bool(printers)
        )
        if printers:
            self._show_result(
                f"{len(printers)} impresora(s) detectada(s) localmente; elija una.",
                "success",
            )
        else:
            self._show_result("Windows no informó impresoras disponibles.", "warning")

    def selected_reference(self) -> OrderReference | None:
        data = self.order_combo.currentData()
        if data is None:
            return None
        source, source_order_id, store_id = data
        return OrderReference(source, source_order_id, store_id)

    def generate_preview(self) -> None:
        reference = self.selected_reference()
        if reference is None:
            self._show_result("Primero registra o selecciona un pedido.", "error")
            return
        kind = DocumentKind(self.kind_combo.currentData())
        try:
            preview = self._service.preview_internal(reference, kind)
        except Exception as error:
            self._show_result(str(error), "error")
            return
        self.load_preview(preview)

    def open_external_pdf(self) -> None:
        reference = self.selected_reference()
        if reference is None:
            self._show_result("Selecciona el pedido asociado al comprobante.", "error")
            return
        file_name, _ = QFileDialog.getOpenFileName(
            self,
            "Abrir boleta, factura o comprobante existente",
            "",
            "Documentos PDF (*.pdf)",
        )
        if not file_name:
            return
        try:
            preview = self._service.preview_external(reference, Path(file_name))
        except Exception as error:
            self._show_result(str(error), "error")
            return
        self.load_preview(preview)

    def load_preview(self, preview: DocumentPreview) -> None:
        self._pdf_document.close()
        error = self._pdf_document.load(str(preview.path))
        if error != QPdfDocument.Error.None_:
            self._show_result("Qt no pudo mostrar el PDF seleccionado.", "error")
            self._preview = None
            self.export_button.setEnabled(False)
            self.print_button.setEnabled(False)
            return
        self._preview = preview
        self.export_button.setEnabled(True)
        self.print_button.setEnabled(self.printer_combo.isEnabled())
        self._show_result(
            f"Vista previa cargada: {DOCUMENT_NAMES[preview.kind]}. Revisa antes de continuar.",
            "success",
        )
        self.refresh_history()

    def export_pdf(self) -> None:
        if self._preview is None:
            return
        suggested = f"{self._preview.kind.value}-{self._preview.reference.source_order_id}.pdf"
        file_name, _ = QFileDialog.getSaveFileName(
            self,
            "Exportar documento",
            suggested,
            "Documentos PDF (*.pdf)",
        )
        if not file_name:
            return
        try:
            destination = self._service.export(self._preview, Path(file_name))
        except Exception as error:
            self._show_result(str(error), "error")
            return
        self._show_result(f"PDF exportado como {destination.name}.", "success")
        self.refresh_history()

    def print_pdf(self) -> None:
        if self._preview is None or not self.printer_combo.currentText():
            return
        answer = QMessageBox.question(
            self,
            "Confirmar impresión",
            f"¿Imprimir {self.copies.value()} copia(s) en {self.printer_combo.currentText()}?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            self._service.print(
                self._preview,
                printer_name=self.printer_combo.currentText(),
                copies=self.copies.value(),
                confirmed=True,
            )
        except Exception as error:
            self._show_result(str(error), "error")
            self.refresh_history()
            return
        self._show_result("Trabajo enviado correctamente a la impresora.", "success")
        self.refresh_history()

    def refresh_history(self) -> None:
        jobs = self._service.history(limit=50)
        self.history_table.setRowCount(len(jobs))
        for row_index, job in enumerate(jobs):
            values = (
                job.created_at.strftime("%d/%m %H:%M"),
                job.reference.source_order_id,
                DOCUMENT_NAMES[job.document_kind],
                JOB_STATUS_NAMES[job.status],
            )
            for column_index, value in enumerate(values):
                item = QTableWidgetItem(value)
                if job.status == PrintJobStatus.FAILED:
                    item.setToolTip(job.error_message or "Error de impresión")
                self.history_table.setItem(row_index, column_index, item)

    def _show_result(self, message: str, state: str) -> None:
        self.result_label.setText(message)
        self.result_label.setObjectName(state)
        self.result_label.style().unpolish(self.result_label)
        self.result_label.style().polish(self.result_label)

"""Casos de uso seguros para previsualizar, exportar e imprimir."""

from __future__ import annotations

import re
import shutil
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

from pypdf import PdfReader

from roketmonster.modules.orders.application.services import (
    OrderManagementService,
    OrderReference,
)
from roketmonster.modules.printing.application.ports import (
    OrderDocumentRenderer,
    PrinterGateway,
    PrintJobRepository,
)
from roketmonster.modules.printing.domain.models import (
    DocumentKind,
    DocumentPreview,
    PrintJob,
    PrintJobStatus,
)


class PrintConfirmationRequired(RuntimeError):
    """Imprimir requiere una confirmación posterior a la vista previa."""


class InvalidPdfError(ValueError):
    """El PDF no cumple las condiciones de lectura segura."""


class PrintingService:
    def __init__(
        self,
        orders: OrderManagementService,
        renderer: OrderDocumentRenderer,
        jobs: PrintJobRepository,
        printers: PrinterGateway,
        preview_directory: Path,
    ):
        self._orders = orders
        self._renderer = renderer
        self._jobs = jobs
        self._printers = printers
        self._preview_directory = preview_directory.resolve()

    def available_printers(self) -> list[str]:
        return self._printers.available_printers()

    def preview_internal(
        self,
        reference: OrderReference,
        kind: DocumentKind,
    ) -> DocumentPreview:
        if kind == DocumentKind.EXTERNAL_PDF:
            raise ValueError("Seleccione un PDF externo existente.")
        order = self._orders.get(reference)
        safe_order_id = re.sub(r"[^A-Za-z0-9_-]+", "-", order.source_order_id).strip("-")
        unique = uuid4().hex[:8]
        output_path = self._preview_directory / f"{kind.value}-{safe_order_id}-{unique}.pdf"
        rendered_path = self._renderer.render(order, kind, output_path)
        self._validate_pdf(rendered_path)
        return self._register_preview(reference, kind, rendered_path)

    def preview_external(
        self,
        reference: OrderReference,
        path: Path,
    ) -> DocumentPreview:
        validated_path = self._validate_pdf(path)
        return self._register_preview(reference, DocumentKind.EXTERNAL_PDF, validated_path)

    def export(self, preview: DocumentPreview, destination: Path) -> Path:
        destination = destination.resolve()
        if destination.suffix.lower() != ".pdf":
            destination = destination.with_suffix(".pdf")
        destination.parent.mkdir(parents=True, exist_ok=True)
        if preview.path.resolve() != destination:
            shutil.copy2(preview.path, destination)
        self._jobs.update(
            preview.job_id,
            PrintJobStatus.EXPORTED,
            file_path=str(destination),
        )
        return destination

    def print(
        self,
        preview: DocumentPreview,
        *,
        printer_name: str,
        copies: int = 1,
        confirmed: bool = False,
    ) -> None:
        if not confirmed:
            raise PrintConfirmationRequired("Revise el PDF y confirme antes de imprimir.")
        if copies < 1 or copies > 10:
            raise ValueError("Las copias deben estar entre 1 y 10.")
        if printer_name not in self.available_printers():
            raise ValueError("La impresora seleccionada ya no está disponible.")
        try:
            self._printers.print_pdf(preview.path, printer_name, copies)
        except Exception as error:
            self._jobs.update(
                preview.job_id,
                PrintJobStatus.FAILED,
                printer_name=printer_name,
                copies=copies,
                error_message=str(error)[:1000],
            )
            raise
        self._jobs.update(
            preview.job_id,
            PrintJobStatus.PRINTED,
            printer_name=printer_name,
            copies=copies,
        )

    def history(self, *, limit: int = 100) -> list[PrintJob]:
        return self._jobs.list(limit=limit)

    def _register_preview(
        self,
        reference: OrderReference,
        kind: DocumentKind,
        path: Path,
    ) -> DocumentPreview:
        now = datetime.now(UTC)
        job = PrintJob(
            reference=reference,
            document_kind=kind,
            status=PrintJobStatus.PREVIEWED,
            file_path=str(path),
            created_at=now,
            updated_at=now,
        )
        job_id = self._jobs.create(job)
        return DocumentPreview(job_id=job_id, reference=reference, kind=kind, path=path)

    @staticmethod
    def _validate_pdf(path: Path) -> Path:
        path = path.resolve()
        if path.suffix.lower() != ".pdf" or not path.is_file():
            raise InvalidPdfError("Seleccione un archivo PDF válido.")
        if path.stat().st_size == 0 or path.stat().st_size > 50 * 1024 * 1024:
            raise InvalidPdfError("El PDF está vacío o supera el límite de 50 MB.")
        try:
            reader = PdfReader(path)
            if reader.is_encrypted:
                raise InvalidPdfError("No se admiten PDFs protegidos con contraseña.")
            page_count = len(reader.pages)
        except InvalidPdfError:
            raise
        except Exception as error:
            raise InvalidPdfError("El PDF está dañado o no puede leerse.") from error
        if page_count < 1 or page_count > 100:
            raise InvalidPdfError("El PDF debe contener entre 1 y 100 páginas.")
        return path

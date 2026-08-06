"""Contratos reemplazables para PDFs, persistencia e impresoras."""

from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path

from roketmonster.modules.orders.domain.models import SalesOrder
from roketmonster.modules.printing.domain.models import (
    DocumentKind,
    PrintJob,
    PrintJobStatus,
)


class OrderDocumentRenderer(ABC):
    @abstractmethod
    def render(self, order: SalesOrder, kind: DocumentKind, output_path: Path) -> Path:
        """Genera un PDF interno estático y devuelve su ruta."""


class PrinterGateway(ABC):
    @abstractmethod
    def available_printers(self) -> list[str]:
        """Lista impresoras instaladas visibles para la aplicación."""

    @abstractmethod
    def print_pdf(self, path: Path, printer_name: str, copies: int) -> None:
        """Envía un PDF validado a una impresora instalada."""


class PrintJobRepository(ABC):
    @abstractmethod
    def create(self, job: PrintJob) -> int:
        """Registra un trabajo y devuelve su identidad interna."""

    @abstractmethod
    def update(
        self,
        job_id: int,
        status: PrintJobStatus,
        *,
        printer_name: str | None = None,
        copies: int = 1,
        file_path: str | None = None,
        error_message: str | None = None,
    ) -> None:
        """Actualiza el resultado operativo del trabajo."""

    @abstractmethod
    def list(self, *, limit: int = 100) -> list[PrintJob]:
        """Lista los trabajos más recientes."""

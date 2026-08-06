"""Adaptador de impresoras instaladas mediante Qt Print Support."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtGui import QPainter
from PySide6.QtPdf import QPdfDocument
from PySide6.QtPrintSupport import QPrinter, QPrinterInfo

from roketmonster.modules.printing.application.ports import PrinterGateway


class QtPrinterGateway(PrinterGateway):
    def available_printers(self) -> list[str]:
        names = {
            printer.printerName().strip()
            for printer in QPrinterInfo.availablePrinters()
            if printer.printerName().strip()
        }
        return sorted(names, key=str.casefold)

    def print_pdf(self, path: Path, printer_name: str, copies: int) -> None:
        document = QPdfDocument()
        error = document.load(str(path))
        if error != QPdfDocument.Error.None_:
            raise RuntimeError("Qt no pudo cargar el PDF para imprimir.")

        printer = QPrinter(QPrinter.PrinterMode.HighResolution)
        printer.setPrinterName(printer_name)
        printer.setCopyCount(copies)
        if not printer.isValid():
            document.close()
            raise RuntimeError("La impresora seleccionada no está disponible.")

        painter = QPainter()
        if not painter.begin(printer):
            document.close()
            raise RuntimeError("No fue posible iniciar el trabajo de impresión.")
        try:
            page_rect = printer.pageLayout().paintRectPixels(printer.resolution())
            for page_number in range(document.pageCount()):
                if page_number > 0 and not printer.newPage():
                    raise RuntimeError("La impresora no pudo crear una nueva página.")
                image = document.render(page_number, page_rect.size())
                painter.drawImage(page_rect.topLeft(), image)
        finally:
            painter.end()
            document.close()

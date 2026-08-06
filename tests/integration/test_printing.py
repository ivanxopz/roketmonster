import tempfile
import unittest
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

from pypdf import PdfReader

from roketmonster.infrastructure.database import create_database_engine, create_session_factory
from roketmonster.modules.orders.application.services import (
    OrderManagementService,
    OrderReference,
)
from roketmonster.modules.orders.domain.models import Customer, OrderItem, SalesOrder
from roketmonster.modules.orders.infrastructure.orm import Base
from roketmonster.modules.orders.infrastructure.sqlite_repository import SqliteOrderRepository
from roketmonster.modules.printing.application.ports import PrinterGateway
from roketmonster.modules.printing.application.services import (
    InvalidPdfError,
    PrintConfirmationRequired,
    PrintingService,
)
from roketmonster.modules.printing.domain.models import DocumentKind, PrintJobStatus
from roketmonster.modules.printing.infrastructure.orm import PrintJobRecord  # noqa: F401
from roketmonster.modules.printing.infrastructure.pdf_renderer import ReportLabOrderRenderer
from roketmonster.modules.printing.infrastructure.sqlite_repository import (
    SqlitePrintJobRepository,
)


class FakePrinterGateway(PrinterGateway):
    def __init__(self):
        self.calls: list[tuple[Path, str, int]] = []
        self.should_fail = False

    def available_printers(self) -> list[str]:
        return ["Impresora de prueba"]

    def print_pdf(self, path: Path, printer_name: str, copies: int) -> None:
        if self.should_fail:
            raise RuntimeError("Impresora sin papel")
        self.calls.append((path, printer_name, copies))


def printing_order() -> SalesOrder:
    return SalesOrder(
        source="manual",
        source_order_id="PRINT-100",
        placed_at=datetime(2026, 8, 6, 15, 30, tzinfo=UTC),
        customer=Customer(
            name="Cliente de prueba",
            email="cliente@example.com",
            phone="+56 9 1234 5678",
        ),
        items=[
            OrderItem(
                sku="TAZA-11",
                name="Taza sublimada",
                quantity=2,
                unit_price=Decimal("6500"),
                total=Decimal("13000"),
            ),
            OrderItem(
                sku="STK-01",
                name="Set de stickers",
                quantity=4,
                unit_price=Decimal("1500"),
                total=Decimal("6000"),
            ),
        ],
        subtotal=Decimal("19000"),
        grand_total=Decimal("19000"),
        notes="Entregar por la tarde.",
    )


class PrintingTests(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary_directory.name)
        self.engine = create_database_engine("sqlite:///:memory:")
        Base.metadata.create_all(self.engine)
        session_factory = create_session_factory(self.engine)
        order_repository = SqliteOrderRepository(session_factory)
        order_repository.save(printing_order())
        self.reference = OrderReference("manual", "PRINT-100")
        self.gateway = FakePrinterGateway()
        self.jobs = SqlitePrintJobRepository(session_factory)
        self.service = PrintingService(
            orders=OrderManagementService(order_repository),
            renderer=ReportLabOrderRenderer(),
            jobs=self.jobs,
            printers=self.gateway,
            preview_directory=self.root / "previews",
        )

    def tearDown(self):
        self.engine.dispose()
        self.temporary_directory.cleanup()

    def test_generates_three_readable_internal_documents(self):
        expected_titles = {
            DocumentKind.ORDER_SHEET: "Ficha interna de pedido",
            DocumentKind.PICKING_LIST: "Lista de preparación",
            DocumentKind.DISPATCH_LIST: "Lista de despacho",
        }
        for kind, title in expected_titles.items():
            preview = self.service.preview_internal(self.reference, kind)
            reader = PdfReader(preview.path)
            text = "\n".join(page.extract_text() or "" for page in reader.pages)

            self.assertEqual(len(reader.pages), 1)
            self.assertIn(title, text)
            self.assertIn("PRINT-100", text)
            self.assertIn("No es un DTE", text)
        self.assertEqual(len(self.service.history()), 3)

    def test_preview_is_required_before_printing_and_export_is_audited(self):
        preview = self.service.preview_internal(self.reference, DocumentKind.ORDER_SHEET)
        destination = self.root / "exportado.pdf"

        with self.assertRaises(PrintConfirmationRequired):
            self.service.print(
                preview,
                printer_name="Impresora de prueba",
            )
        exported = self.service.export(preview, destination)
        self.service.print(
            preview,
            printer_name="Impresora de prueba",
            copies=2,
            confirmed=True,
        )

        self.assertTrue(exported.is_file())
        self.assertEqual(self.gateway.calls, [(preview.path, "Impresora de prueba", 2)])
        self.assertEqual(self.service.history()[0].status, PrintJobStatus.PRINTED)

    def test_printer_failure_is_audited(self):
        preview = self.service.preview_internal(self.reference, DocumentKind.PICKING_LIST)
        self.gateway.should_fail = True

        with self.assertRaisesRegex(RuntimeError, "sin papel"):
            self.service.print(
                preview,
                printer_name="Impresora de prueba",
                confirmed=True,
            )

        job = self.service.history()[0]
        self.assertEqual(job.status, PrintJobStatus.FAILED)
        self.assertEqual(job.error_message, "Impresora sin papel")

    def test_external_pdf_is_validated_without_modification(self):
        generated = self.service.preview_internal(self.reference, DocumentKind.DISPATCH_LIST)
        external = self.service.preview_external(self.reference, generated.path)
        invalid = self.root / "comprobante.pdf"
        invalid.write_text("no es un pdf", encoding="utf-8")

        self.assertEqual(external.kind, DocumentKind.EXTERNAL_PDF)
        self.assertEqual(external.path, generated.path)
        with self.assertRaises(InvalidPdfError):
            self.service.preview_external(self.reference, invalid)


if __name__ == "__main__":
    unittest.main()

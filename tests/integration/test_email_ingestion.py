import tempfile
import unittest
from datetime import UTC, datetime
from decimal import Decimal
from email.message import EmailMessage
from io import BytesIO
from pathlib import Path

from pypdf import PdfWriter

from roketmonster.infrastructure.database import create_database_engine, create_session_factory
from roketmonster.modules.email_ingestion.application.services import (
    DuplicateEmailError,
    EmailConfirmationRequired,
    EmailIngestionService,
    InvalidEmailImport,
)
from roketmonster.modules.email_ingestion.infrastructure.document_storage import (
    LocalDocumentStorage,
)
from roketmonster.modules.email_ingestion.infrastructure.eml_reader import EmlReader
from roketmonster.modules.email_ingestion.infrastructure.orm import (
    EmailIngestionRecord,  # noqa: F401
)
from roketmonster.modules.email_ingestion.infrastructure.sqlite_repository import (
    SqliteEmailIngestionRepository,
)
from roketmonster.modules.orders.application.services import (
    OrderManagementService,
    OrderReference,
)
from roketmonster.modules.orders.domain.models import Customer, OrderItem, SalesOrder
from roketmonster.modules.orders.infrastructure.orm import Base
from roketmonster.modules.orders.infrastructure.sqlite_repository import SqliteOrderRepository


def pdf_bytes() -> bytes:
    stream = BytesIO()
    writer = PdfWriter()
    writer.add_blank_page(width=200, height=200)
    writer.write(stream)
    return stream.getvalue()


def write_email(
    path: Path, *, order_id: str = "EMAIL-100", attachment: bytes | None = None
) -> None:
    message = EmailMessage()
    message["Subject"] = f"Nuevo pedido #{order_id}"
    message["From"] = "ventas@tienda.cl"
    message["To"] = "pedidos@empresa.cl"
    message["Date"] = "Thu, 06 Aug 2026 12:00:00 -0400"
    message["Message-ID"] = f"<{order_id}@tienda.cl>"
    message.set_content(
        "Cliente: Ana Pérez\nCorreo: ana@example.com\nTeléfono: +56912345678\n"
        "2 x Taza sublimada\nSticker logo x 3\n"
    )
    message.add_attachment(
        attachment if attachment is not None else pdf_bytes(),
        maintype="application",
        subtype="pdf",
        filename=f"boleta-{order_id}.pdf",
    )
    path.write_bytes(message.as_bytes())


class EmailIngestionTests(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary_directory.name)
        self.engine = create_database_engine("sqlite:///:memory:")
        Base.metadata.create_all(self.engine)
        factory = create_session_factory(self.engine)
        self.repository = SqliteOrderRepository(factory)
        self.management = OrderManagementService(self.repository)
        self.service = EmailIngestionService(
            reader=EmlReader(),
            ingestions=SqliteEmailIngestionRepository(factory),
            documents=LocalDocumentStorage(self.root / "documents"),
            orders=self.management,
            order_repository=self.repository,
        )

    def tearDown(self):
        self.engine.dispose()
        self.temporary_directory.cleanup()

    def test_previews_and_commits_new_order_idempotently(self):
        path = self.root / "venta.eml"
        write_email(path)

        preview = self.service.preview(path)

        self.assertEqual(preview.order_id_candidate, "EMAIL-100")
        self.assertEqual(
            [(item.name, item.quantity) for item in preview.items],
            [("Taza sublimada", 2), ("Sticker logo", 3)],
        )
        self.assertTrue(preview.attachments[0].valid)
        with self.assertRaises(EmailConfirmationRequired):
            self.service.commit(preview)

        reference = self.service.commit(preview, confirmed=True)
        stored = self.management.get(reference)

        self.assertEqual(reference.source, "email")
        self.assertEqual(stored.customer.name, "Ana Pérez")
        self.assertTrue(Path(stored.documents[0].file_path).is_file())
        self.assertEqual(len(self.service.history()), 1)
        with self.assertRaises(DuplicateEmailError):
            self.service.commit(preview, confirmed=True)

    def test_associates_to_existing_order_without_replacing_products(self):
        existing = SalesOrder(
            source="shopify",
            source_order_id="WEB-20",
            placed_at=datetime(2026, 8, 6, tzinfo=UTC),
            customer=Customer(name="Cliente original"),
            items=[
                OrderItem(
                    name="Producto original",
                    quantity=7,
                    unit_price=Decimal("1"),
                    total=Decimal("7"),
                )
            ],
            subtotal=Decimal("7"),
            grand_total=Decimal("7"),
        )
        self.repository.save(existing)
        path = self.root / "existente.eml"
        write_email(path, order_id="WEB-20")

        preview = self.service.preview(path)
        reference = OrderReference("shopify", "WEB-20")
        self.assertEqual(preview.matched_reference, reference)
        self.service.commit(preview, confirmed=True)

        stored = self.management.get(reference)
        self.assertEqual(stored.items[0].name, "Producto original")
        self.assertEqual(stored.items[0].quantity, 7)
        self.assertEqual(len(stored.documents), 1)

    def test_invalid_pdf_blocks_import(self):
        path = self.root / "invalido.eml"
        write_email(path, attachment=b"not-a-pdf")

        preview = self.service.preview(path)

        self.assertFalse(preview.attachments[0].valid)
        with self.assertRaises(InvalidEmailImport):
            self.service.commit(preview, confirmed=True)
        self.assertEqual(self.repository.list(), [])


if __name__ == "__main__":
    unittest.main()

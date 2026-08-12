import tempfile
import unittest
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from zipfile import ZipFile

from openpyxl import load_workbook

from roketmonster.infrastructure.database import create_database_engine, create_session_factory
from roketmonster.modules.orders.application.services import (
    OrderArchiveConfirmationRequired,
    OrderArchivingService,
)
from roketmonster.modules.orders.domain.models import (
    Customer,
    OrderItem,
    OrderStatus,
    SalesOrder,
)
from roketmonster.modules.orders.infrastructure.orm import Base
from roketmonster.modules.orders.infrastructure.sqlite_repository import SqliteOrderRepository
from roketmonster.modules.orders.infrastructure.xlsx_archive_writer import XlsxOrderArchiveWriter


def archived_order(order_id: str, placed_at: datetime) -> SalesOrder:
    return SalesOrder(
        source="shopify",
        source_order_id=order_id,
        store_id="portfolio",
        status=OrderStatus.READY,
        placed_at=placed_at,
        customer=Customer(
            name=f"Cliente {order_id}",
            email=f"{order_id.lower()}@example.com",
            phone="+56911112222",
        ),
        items=[
            OrderItem(
                sku=f"SKU-{order_id}",
                name="Agenda personalizada",
                variant="Azul",
                quantity=2,
                unit_price=Decimal("5000"),
                total=Decimal("10000"),
            )
        ],
        subtotal=Decimal("10000"),
        grand_total=Decimal("10000"),
        notes="Pedido listo para retirar de la visual.",
    )


class OrderArchivingTests(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.engine = create_database_engine("sqlite:///:memory:")
        Base.metadata.create_all(self.engine)
        self.repository = SqliteOrderRepository(create_session_factory(self.engine))
        self.directory = Path(self.temporary_directory.name) / "archives"
        self.service = OrderArchivingService(
            self.repository,
            XlsxOrderArchiveWriter(),
            self.directory,
        )

    def tearDown(self):
        self.engine.dispose()
        self.temporary_directory.cleanup()

    def test_archive_requires_confirmation(self):
        order = archived_order("READY-1", datetime(2026, 7, 1, 10, 0, tzinfo=UTC))

        with self.assertRaises(OrderArchiveConfirmationRequired):
            self.service.archive([order])

    def test_archive_creates_detailed_xlsx_and_hides_orders(self):
        first = archived_order("READY-1", datetime(2026, 7, 1, 10, 0, tzinfo=UTC))
        second = archived_order("READY-2", datetime(2026, 8, 10, 12, 0, tzinfo=UTC))
        self.repository.save_many([first, second])
        archived_at = datetime(2026, 8, 12, 15, 30, tzinfo=UTC)

        result = self.service.archive(
            self.repository.search(status=OrderStatus.READY),
            confirmed=True,
            archived_at=archived_at,
        )

        self.assertEqual(result.order_count, 2)
        self.assertTrue(result.path.is_file())
        self.assertEqual(result.path.parent, self.directory / "2026" / "08")
        self.assertIn("desde_2026-07-01", result.path.name)
        self.assertEqual(self.repository.search(status=OrderStatus.READY), [])
        self.assertEqual(self.repository.count_by_status()[OrderStatus.READY], 0)
        preserved = self.repository.get(
            source="shopify", source_order_id="READY-1", store_id="portfolio"
        )
        self.assertIsNotNone(preserved)
        history = self.repository.history(
            source="shopify", source_order_id="READY-1", store_id="portfolio"
        )
        self.assertIn("order_archived", [event.event_type for event in history])

        workbook = load_workbook(result.path, read_only=True, data_only=True)
        try:
            self.assertEqual(workbook.sheetnames, ["Pedidos archivados", "Resumen"])
            details = workbook["Pedidos archivados"]
            headers = [cell.value for cell in next(details.iter_rows(min_row=1, max_row=1))]
            self.assertIn("Pedido más antiguo del lote", headers)
            self.assertIn("Retirado de la visual", headers)
            self.assertEqual(details.max_row, 3)
            summary = workbook["Resumen"]
            self.assertEqual(summary["B1"].value, 2)
            self.assertEqual(summary["B3"].value.date(), datetime(2026, 7, 1).date())
            self.assertEqual(
                summary["B4"].value,
                archived_at.astimezone().replace(tzinfo=None),
            )
        finally:
            workbook.close()

        with ZipFile(result.path) as archive:
            worksheet_xml = archive.read("xl/worksheets/sheet1.xml")
            table_xml = archive.read("xl/tables/table1.xml")
        self.assertNotIn(b"<autoFilter", worksheet_xml)
        self.assertIn(b"<autoFilter", table_xml)


if __name__ == "__main__":
    unittest.main()

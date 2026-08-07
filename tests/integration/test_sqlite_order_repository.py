import unittest
from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy import event

from roketmonster.infrastructure.database import create_database_engine, create_session_factory
from roketmonster.modules.orders.application.services import (
    OrderChangeConfirmationRequired,
    OrderManagementService,
    OrderReference,
)
from roketmonster.modules.orders.domain.models import (
    Customer,
    DocumentType,
    OrderDocument,
    OrderItem,
    OrderStatus,
    SalesOrder,
)
from roketmonster.modules.orders.infrastructure.orm import Base
from roketmonster.modules.orders.infrastructure.sqlite_repository import SqliteOrderRepository


def order_fixture(*, quantity: int = 2, status: OrderStatus = OrderStatus.CONFIRMED) -> SalesOrder:
    return SalesOrder(
        source="shopify",
        source_order_id="ORDER-100",
        store_id="STORE-1",
        status=status,
        placed_at=datetime(2026, 8, 6, 12, 0, tzinfo=UTC),
        customer=Customer(name="Cliente", email="cliente@example.com"),
        items=[
            OrderItem(
                external_id="LINE-1",
                sku="SKU-1",
                name="Producto",
                variant="Azul",
                quantity=quantity,
                unit_price=Decimal("1500"),
                total=Decimal("3000"),
            )
        ],
        currency="CLP",
        subtotal=Decimal("3000"),
        grand_total=Decimal("3000"),
        documents=[
            OrderDocument(
                document_type=DocumentType.RECEIPT,
                external_id="DOC-1",
                file_name="boleta.pdf",
            )
        ],
    )


class SqliteOrderRepositoryTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_database_engine("sqlite:///:memory:")
        Base.metadata.create_all(self.engine)
        self.repository = SqliteOrderRepository(create_session_factory(self.engine))
        self.management = OrderManagementService(self.repository)

    def tearDown(self):
        self.engine.dispose()

    def test_saves_and_reads_complete_order(self):
        order_id = self.repository.save(order_fixture())
        stored = self.repository.get(
            source="shopify", source_order_id="ORDER-100", store_id="STORE-1"
        )

        self.assertGreater(order_id, 0)
        self.assertIsNotNone(stored)
        self.assertEqual(stored.items[0].quantity, 2)
        self.assertEqual(stored.documents[0].file_name, "boleta.pdf")

    def test_repeated_save_updates_without_duplicate(self):
        first_id = self.repository.save(order_fixture())
        second_id = self.repository.save(order_fixture(quantity=4))
        stored = self.repository.get(
            source="shopify", source_order_id="ORDER-100", store_id="STORE-1"
        )

        self.assertEqual(first_id, second_id)
        self.assertEqual(len(self.repository.list()), 1)
        self.assertEqual(stored.items[0].quantity, 4)

    def test_status_changes_are_audited_once(self):
        self.repository.save(order_fixture())

        changed = self.repository.update_status(
            source="shopify",
            source_order_id="ORDER-100",
            store_id="STORE-1",
            status=OrderStatus.PREPARING,
            message="Preparación iniciada.",
        )
        repeated = self.repository.update_status(
            source="shopify",
            source_order_id="ORDER-100",
            store_id="STORE-1",
            status=OrderStatus.PREPARING,
        )
        history = self.repository.history(
            source="shopify", source_order_id="ORDER-100", store_id="STORE-1"
        )

        self.assertTrue(changed)
        self.assertTrue(repeated)
        self.assertEqual(
            [event.event_type for event in history],
            ["order_created", "status_changed"],
        )
        self.assertEqual(history[-1].new_status, OrderStatus.PREPARING)

    def test_unknown_order_is_not_updated(self):
        updated = self.repository.update_status(
            source="shopify",
            source_order_id="UNKNOWN",
            status=OrderStatus.CANCELLED,
        )

        self.assertFalse(updated)

    def test_list_validates_pagination(self):
        with self.assertRaises(ValueError):
            self.repository.list(limit=0)

    def test_searches_customer_product_and_filters_status(self):
        first = order_fixture(status=OrderStatus.CONFIRMED)
        second = order_fixture(status=OrderStatus.PREPARING).model_copy(
            update={
                "source_order_id": "ORDER-200",
                "customer": Customer(name="Ana Pérez", email="ana@example.com"),
                "items": [
                    OrderItem(
                        sku="TAZA-11",
                        name="Taza sublimada",
                        quantity=1,
                        unit_price=Decimal("6500"),
                        total=Decimal("6500"),
                    )
                ],
                "subtotal": Decimal("6500"),
                "grand_total": Decimal("6500"),
            }
        )
        self.repository.save_many([first, second])

        by_customer = self.repository.search(query="Ana Pérez")
        by_sku = self.repository.search(query="TAZA-11")
        literal_wildcard = self.repository.search(query="%")
        preparing = self.repository.search(status=OrderStatus.PREPARING)
        metrics = self.repository.count_by_status()

        self.assertEqual([order.source_order_id for order in by_customer], ["ORDER-200"])
        self.assertEqual([order.source_order_id for order in by_sku], ["ORDER-200"])
        self.assertEqual(literal_wildcard, [])
        self.assertEqual([order.source_order_id for order in preparing], ["ORDER-200"])
        self.assertEqual(metrics[OrderStatus.CONFIRMED], 1)
        self.assertEqual(metrics[OrderStatus.PREPARING], 1)

    def test_large_batch_is_idempotent_and_preserves_identifiers(self):
        orders = [
            order_fixture().model_copy(
                update={
                    "source_order_id": f"BATCH-{index:04d}",
                    "customer": Customer(
                        name=f"Cliente {index}", email=f"cliente{index}@example.com"
                    ),
                }
            )
            for index in range(250)
        ]

        first_ids = self.repository.save_many(orders)
        second_ids = self.repository.save_many(orders)

        self.assertEqual(first_ids, second_ids)
        self.assertEqual(len(set(first_ids)), 250)
        self.assertEqual(len(self.repository.list(limit=1000)), 250)

    def test_existing_order_ids_uses_batches_of_five_hundred(self):
        orders = [
            order_fixture().model_copy(
                update={
                    "source_order_id": f"EXISTS-{index:04d}",
                    "customer": Customer(
                        name=f"Cliente {index}", email=f"exists{index}@example.com"
                    ),
                }
            )
            for index in range(501)
        ]
        self.repository.save_many(orders)
        missing = order_fixture().model_copy(update={"source_order_id": "MISSING"})
        selects: list[str] = []

        def count_order_selects(
            _connection, _cursor, statement, _parameters, _context, _executemany
        ) -> None:
            if "SELECT orders.source_order_id" in statement:
                selects.append(statement)

        event.listen(self.engine, "before_cursor_execute", count_order_selects)
        try:
            existing = self.repository.existing_order_ids([*orders, missing])
        finally:
            event.remove(self.engine, "before_cursor_execute", count_order_selects)

        self.assertEqual(existing, [order.source_order_id for order in orders])
        self.assertEqual(len(selects), 2)

    def test_management_requires_confirmation_and_audits_details(self):
        self.repository.save(order_fixture())
        reference = OrderReference("shopify", "ORDER-100", "STORE-1")

        with self.assertRaises(OrderChangeConfirmationRequired):
            self.management.update_details(
                reference,
                customer_name="Cliente actualizado",
                customer_email="nuevo@example.com",
                customer_phone="+56912345678",
                notes="Entregar por la tarde.",
            )

        self.management.update_details(
            reference,
            customer_name="Cliente actualizado",
            customer_email="nuevo@example.com",
            customer_phone="+56912345678",
            notes="Entregar por la tarde.",
            confirmed=True,
        )
        stored = self.management.get(reference)
        history = self.management.history(reference)

        self.assertEqual(stored.customer.name, "Cliente actualizado")
        self.assertEqual(stored.notes, "Entregar por la tarde.")
        self.assertEqual(history[-1].event_type, "details_updated")

    def test_management_changes_status_with_traceability(self):
        self.repository.save(order_fixture())
        reference = OrderReference("shopify", "ORDER-100", "STORE-1")

        with self.assertRaises(OrderChangeConfirmationRequired):
            self.management.change_status(reference, OrderStatus.READY)
        self.management.change_status(reference, OrderStatus.READY, confirmed=True)

        self.assertEqual(self.management.get(reference).status, OrderStatus.READY)
        self.assertEqual(self.management.history(reference)[-1].new_status, OrderStatus.READY)


if __name__ == "__main__":
    unittest.main()

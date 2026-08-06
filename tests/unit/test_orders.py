import unittest
from datetime import datetime, timezone
from decimal import Decimal

from roketmonster.modules.orders.domain.models import Customer, OrderItem, SalesOrder


def create_order(quantity: int = 2) -> SalesOrder:
    return SalesOrder(
        source="Test Store",
        source_order_id="ORDER-1",
        store_id="STORE-1",
        placed_at=datetime.now(timezone.utc),
        customer=Customer(name="Cliente"),
        items=[
            OrderItem(
                sku="SKU-1",
                name="Producto",
                variant="Azul",
                quantity=quantity,
                unit_price=Decimal("1000"),
                total=Decimal("2000"),
            )
        ],
        subtotal=Decimal("2000"),
        grand_total=Decimal("2000"),
    )


class SalesOrderTests(unittest.TestCase):
    def test_product_and_quantity_are_preserved(self):
        order = create_order()

        self.assertEqual(order.items[0].name, "Producto")
        self.assertEqual(order.items[0].quantity, 2)

    def test_source_is_normalized_and_key_is_stable(self):
        order = create_order()

        self.assertEqual(order.source, "test-store")
        self.assertEqual(order.deduplication_key, "test-store:STORE-1:ORDER-1")

    def test_quantity_must_be_positive(self):
        with self.assertRaises(ValueError):
            create_order(quantity=0)


if __name__ == "__main__":
    unittest.main()

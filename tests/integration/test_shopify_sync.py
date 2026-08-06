import unittest
from decimal import Decimal
from unittest.mock import Mock, patch

from roketmonster.infrastructure.database import create_database_engine, create_session_factory
from roketmonster.modules.orders.domain.models import OrderStatus
from roketmonster.modules.orders.infrastructure.orm import Base
from roketmonster.modules.orders.infrastructure.sqlite_repository import SqliteOrderRepository
from roketmonster.modules.sales_channels.application.services import ChannelConfirmationRequired
from roketmonster.modules.sales_channels.application.shopify_sync import ShopifySyncService
from roketmonster.modules.sales_channels.infrastructure.shopify import (
    API_VERSION,
    ShopifyAdapter,
    ShopifyConnectionError,
)
from tests.unit.test_gmail_sync import MemoryCredentialStore


def money(amount: str) -> dict:
    return {"shopMoney": {"amount": amount, "currencyCode": "CLP"}}


def order_payload() -> dict:
    return {
        "legacyResourceId": "9001",
        "name": "#1001",
        "createdAt": "2026-08-06T16:00:00Z",
        "email": "ana@example.com",
        "phone": "+56912345678",
        "note": "Entregar por la tarde",
        "displayFinancialStatus": "PAID",
        "displayFulfillmentStatus": "UNFULFILLED",
        "currentSubtotalPriceSet": money("12000"),
        "currentShippingPriceSet": money("2500"),
        "currentTotalDiscountsSet": money("0"),
        "currentTotalPriceSet": money("14500"),
        "customer": {"displayName": "Ana Pérez"},
        "lineItems": {
            "nodes": [
                {
                    "id": "gid://shopify/LineItem/10",
                    "name": "Taza personalizada",
                    "sku": "TAZA-11",
                    "quantity": 2,
                    "currentQuantity": 2,
                    "variantTitle": "Blanca",
                    "originalUnitPriceSet": money("6000"),
                    "discountedTotalSet": money("12000"),
                }
            ],
            "pageInfo": {"hasNextPage": False},
        },
    }


def response_for(data: dict) -> Mock:
    response = Mock()
    response.is_redirect = False
    response.headers = {}
    response.content = b"{}"
    response.json.return_value = {"data": data}
    response.raise_for_status.return_value = None
    return response


class ShopifySyncTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_database_engine("sqlite:///:memory:")
        Base.metadata.create_all(self.engine)
        self.repository = SqliteOrderRepository(create_session_factory(self.engine))
        self.store = MemoryCredentialStore()
        self.adapter = ShopifyAdapter(self.store)
        self.token = "shpat_" + "a" * 32
        self.adapter.configure("tienda-demo.myshopify.com", self.token)
        self.service = ShopifySyncService(self.adapter, self.repository)

    def tearDown(self):
        self.engine.dispose()

    def test_previews_normalizes_and_commits_idempotently(self):
        payload = {
            "orders": {
                "nodes": [order_payload()],
                "pageInfo": {"hasNextPage": True, "endCursor": "cursor-seguro"},
            }
        }
        with patch(
            "roketmonster.modules.sales_channels.infrastructure.shopify.requests.post",
            return_value=response_for(payload),
        ) as request:
            preview = self.service.preview()

        order = preview.orders[0]
        self.assertEqual(order.source_order_id, "9001")
        self.assertEqual(order.store_id, "tienda-demo.myshopify.com")
        self.assertEqual(order.customer.name, "Ana Pérez")
        self.assertEqual(order.status, OrderStatus.CONFIRMED)
        self.assertEqual(order.items[0].variant, "Blanca")
        self.assertEqual(order.items[0].quantity, 2)
        self.assertEqual(order.grand_total, Decimal("14500"))
        self.assertEqual(preview.next_cursor, "cursor-seguro")
        call = request.call_args
        self.assertEqual(
            call.args[0],
            f"https://tienda-demo.myshopify.com/admin/api/{API_VERSION}/graphql.json",
        )
        self.assertEqual(call.kwargs["headers"]["X-Shopify-Access-Token"], self.token)
        self.assertNotIn(self.token, str(call.kwargs["json"]))
        self.assertFalse(call.kwargs["allow_redirects"])
        self.assertEqual(call.kwargs["json"]["variables"]["first"], 50)

        with self.assertRaises(ChannelConfirmationRequired):
            self.service.commit(preview)
        first = self.service.commit(preview, confirmed=True)
        second = self.service.commit(preview, confirmed=True)
        self.assertEqual(first, second)
        self.assertEqual(len(self.repository.list()), 1)

    def test_missing_protected_customer_data_uses_explicit_fallback(self):
        order = order_payload()
        order["email"] = None
        order["phone"] = None
        order["customer"] = None
        payload = {"orders": {"nodes": [order], "pageInfo": {"hasNextPage": False}}}
        with patch(
            "roketmonster.modules.sales_channels.infrastructure.shopify.requests.post",
            return_value=response_for(payload),
        ):
            preview = self.service.preview()
        self.assertEqual(preview.orders[0].customer.name, "Cliente Shopify #1001")
        self.assertIsNone(preview.orders[0].customer.email)

    def test_order_with_more_than_100_lines_is_reported_not_truncated(self):
        order = order_payload()
        order["lineItems"]["pageInfo"]["hasNextPage"] = True
        payload = {"orders": {"nodes": [order], "pageInfo": {"hasNextPage": False}}}
        with patch(
            "roketmonster.modules.sales_channels.infrastructure.shopify.requests.post",
            return_value=response_for(payload),
        ):
            preview = self.service.preview()
        self.assertEqual(preview.orders, [])
        self.assertEqual(len(preview.issues), 1)
        self.assertIn("100 líneas", preview.issues[0].message)

    def test_graphql_permission_error_is_sanitized(self):
        response = response_for({})
        response.json.return_value = {"errors": [{"message": "Access denied for orders field"}]}
        with patch(
            "roketmonster.modules.sales_channels.infrastructure.shopify.requests.post",
            return_value=response,
        ):
            result = self.service.test_connection()
        self.assertFalse(result.connected)
        self.assertIn("read_orders", result.message)
        self.assertNotIn(self.token, result.message)

    def test_rejects_non_shopify_hosts_paths_and_invalid_cursors(self):
        adapter = ShopifyAdapter(MemoryCredentialStore())
        for domain in (
            "https://attacker.example",
            "shop.myshopify.com.attacker.example",
            "https://valid.myshopify.com/admin",
        ):
            with self.subTest(domain=domain), self.assertRaises(ShopifyConnectionError):
                adapter.configure(domain, self.token)
        with self.assertRaises(ShopifyConnectionError):
            self.service.preview(cursor="x" * 1001)


if __name__ == "__main__":
    unittest.main()

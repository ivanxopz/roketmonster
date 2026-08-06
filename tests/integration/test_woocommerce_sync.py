import tempfile
import unittest
from decimal import Decimal
from unittest.mock import Mock, patch

from roketmonster.infrastructure.database import create_database_engine, create_session_factory
from roketmonster.modules.orders.domain.models import DocumentType, OrderStatus
from roketmonster.modules.orders.infrastructure.orm import Base
from roketmonster.modules.orders.infrastructure.sqlite_repository import SqliteOrderRepository
from roketmonster.modules.sales_channels.application.services import ChannelConfirmationRequired
from roketmonster.modules.sales_channels.application.woocommerce_sync import (
    WooCommerceSyncService,
)
from roketmonster.modules.sales_channels.infrastructure.woocommerce import (
    WooCommerceAdapter,
    WooCommerceConnectionError,
)
from tests.unit.test_gmail_sync import MemoryCredentialStore


def order_payload() -> dict:
    return {
        "id": 727,
        "number": "WEB-727",
        "status": "processing",
        "currency": "CLP",
        "date_created_gmt": "2026-08-06T16:00:00",
        "total": "14500",
        "shipping_total": "2500",
        "discount_total": "0",
        "customer_note": "Entregar por la tarde",
        "billing": {
            "first_name": "Ana",
            "last_name": "Pérez",
            "email": "ana@example.com",
            "phone": "+56912345678",
        },
        "line_items": [
            {
                "id": 10,
                "name": "Taza personalizada",
                "sku": "TAZA-11",
                "quantity": 2,
                "price": "6000",
                "total": "12000",
            }
        ],
        "meta_data": [
            {
                "id": 90,
                "key": "invoice_pdf",
                "value": "https://tienda.example/documentos/factura-727.pdf",
            },
            {
                "id": 91,
                "key": "invoice_external",
                "value": "https://attacker.example/factura.pdf",
            },
        ],
    }


def response_for(payload: list[dict], *, total_pages: str = "1") -> Mock:
    response = Mock()
    response.is_redirect = False
    response.headers = {"X-WP-TotalPages": total_pages}
    response.content = b"[]"
    response.json.return_value = payload
    response.raise_for_status.return_value = None
    return response


class WooCommerceSyncTests(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.engine = create_database_engine("sqlite:///:memory:")
        Base.metadata.create_all(self.engine)
        self.repository = SqliteOrderRepository(create_session_factory(self.engine))
        self.store = MemoryCredentialStore()
        self.adapter = WooCommerceAdapter(self.store)
        self.adapter.configure(
            "https://tienda.example",
            "ck_" + "a" * 40,
            "cs_" + "b" * 40,
        )
        self.service = WooCommerceSyncService(self.adapter, self.repository)

    def tearDown(self):
        self.engine.dispose()
        self.temporary_directory.cleanup()

    def test_previews_normalizes_and_commits_idempotently(self):
        response = response_for([order_payload()], total_pages="2")
        with patch(
            "roketmonster.modules.sales_channels.infrastructure.woocommerce.requests.get",
            return_value=response,
        ) as request:
            preview = self.service.preview()

        order = preview.orders[0]
        self.assertEqual(order.source_order_id, "727")
        self.assertEqual(order.customer.name, "Ana Pérez")
        self.assertEqual(order.status, OrderStatus.PREPARING)
        self.assertEqual(order.items[0].quantity, 2)
        self.assertEqual(order.grand_total, Decimal("14500"))
        self.assertEqual(len(order.documents), 1)
        self.assertEqual(order.documents[0].document_type, DocumentType.INVOICE)
        self.assertEqual(preview.next_cursor, "2")
        self.assertEqual(request.call_args.kwargs["auth"], ("ck_" + "a" * 40, "cs_" + "b" * 40))
        self.assertNotIn("consumer_key", request.call_args.kwargs["params"])
        self.assertFalse(request.call_args.kwargs["allow_redirects"])

        with self.assertRaises(ChannelConfirmationRequired):
            self.service.commit(preview)
        first = self.service.commit(preview, confirmed=True)
        second = self.service.commit(preview, confirmed=True)

        self.assertEqual(first, second)
        self.assertEqual(len(self.repository.list()), 1)

    def test_invalid_order_is_reported_without_blocking_valid_orders(self):
        invalid = order_payload()
        invalid["id"] = 728
        invalid["line_items"] = []
        response = response_for([order_payload(), invalid])
        with patch(
            "roketmonster.modules.sales_channels.infrastructure.woocommerce.requests.get",
            return_value=response,
        ):
            preview = self.service.preview()

        self.assertEqual(len(preview.orders), 1)
        self.assertEqual(len(preview.issues), 1)
        self.assertEqual(preview.issues[0].source_order_id, "728")
        self.assertTrue(preview.can_commit)

    def test_rejects_redirects_to_protect_basic_auth_credentials(self):
        response = response_for([])
        response.is_redirect = True
        with patch(
            "roketmonster.modules.sales_channels.infrastructure.woocommerce.requests.get",
            return_value=response,
        ), self.assertRaises(WooCommerceConnectionError):
            self.service.preview()

    def test_requires_clean_https_url_and_standard_key_formats(self):
        adapter = WooCommerceAdapter(MemoryCredentialStore())
        with self.assertRaises(WooCommerceConnectionError):
            adapter.configure("http://tienda.example", "ck_" + "a" * 40, "cs_" + "b" * 40)
        with self.assertRaises(WooCommerceConnectionError):
            adapter.configure("https://tienda.example", "bad", "cs_" + "b" * 40)


if __name__ == "__main__":
    unittest.main()

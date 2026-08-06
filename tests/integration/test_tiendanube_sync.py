import json
import unittest
from decimal import Decimal
from unittest.mock import Mock, patch
from urllib.parse import parse_qs, urlparse

from requests import HTTPError

from roketmonster.infrastructure.database import create_database_engine, create_session_factory
from roketmonster.modules.orders.domain.models import OrderStatus
from roketmonster.modules.orders.infrastructure.orm import Base
from roketmonster.modules.orders.infrastructure.sqlite_repository import SqliteOrderRepository
from roketmonster.modules.sales_channels.application.services import ChannelConfirmationRequired
from roketmonster.modules.sales_channels.application.tiendanube_sync import TiendanubeSyncService
from roketmonster.modules.sales_channels.infrastructure.tiendanube import (
    TOKEN_KEY,
    TiendanubeAdapter,
    TiendanubeConnectionError,
)
from tests.unit.test_gmail_sync import MemoryCredentialStore


def response_json(payload: object, *, headers: dict | None = None, status: int = 200) -> Mock:
    response = Mock()
    response.is_redirect = False
    response.status_code = status
    response.headers = headers or {}
    response.content = json.dumps(payload).encode("utf-8")
    response.json.return_value = payload
    if status >= 400:
        response.raise_for_status.side_effect = HTTPError(response=response)
    else:
        response.raise_for_status.return_value = None
    return response


def order_payload() -> dict:
    return {
        "id": 871254203,
        "store_id": "817495",
        "number": 306,
        "contact_email": "ana@example.com",
        "contact_name": "Ana Pérez",
        "contact_phone": "+56912345678",
        "subtotal": "12000",
        "discount": "1000",
        "total": "13500",
        "currency": "CLP",
        "note": "Entregar por la tarde",
        "created_at": "2026-08-06T16:00:00+0000",
        "status": "open",
        "payment_status": "paid",
        "shipping_status": "unpacked",
        "products": [
            {
                "id": 1069053829,
                "name": "Taza personalizada",
                "price": "6000",
                "quantity": 2,
                "sku": "TAZA-11",
                "variant_values": ["Blanca"],
            }
        ],
    }


class TiendanubeSyncTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_database_engine("sqlite:///:memory:")
        Base.metadata.create_all(self.engine)
        self.repository = SqliteOrderRepository(create_session_factory(self.engine))
        self.store = MemoryCredentialStore()
        self.adapter = TiendanubeAdapter(self.store)
        self.adapter.configure(
            "123456",
            "secret-tiendanube-123456789",
            "https://portfolio.example/tiendanube/callback",
        )
        self.service = TiendanubeSyncService(self.adapter, self.repository)

    def tearDown(self):
        self.engine.dispose()

    def authorize(self) -> None:
        authorization_url = self.adapter.begin_authorization()
        state = parse_qs(urlparse(authorization_url).query)["state"][0]
        token = {
            "access_token": "tiendanube-access-token-123456789",
            "token_type": "bearer",
            "scope": "read_orders",
            "user_id": "817495",
        }
        callback = f"https://portfolio.example/tiendanube/callback?code=CODE&state={state}"
        with patch(
            "roketmonster.modules.sales_channels.infrastructure.tiendanube.requests.post",
            return_value=response_json(token),
        ):
            self.adapter.complete_authorization(callback)

    def test_oauth_validates_state_callback_and_stores_token(self):
        authorization_url = self.adapter.begin_authorization()
        parsed = urlparse(authorization_url)
        state = parse_qs(parsed.query)["state"][0]
        self.assertEqual(parsed.hostname, "www.tiendanube.com")
        self.assertEqual(parsed.path, "/apps/123456/authorize")
        self.assertNotIn("client_secret", authorization_url)

        token = {
            "access_token": "tiendanube-access-token-123456789",
            "token_type": "bearer",
            "scope": "read_orders",
            "user_id": "817495",
        }
        callback = f"https://portfolio.example/tiendanube/callback?code=CODE&state={state}"
        with patch(
            "roketmonster.modules.sales_channels.infrastructure.tiendanube.requests.post",
            return_value=response_json(token),
        ) as request:
            store_id = self.adapter.complete_authorization(callback)

        self.assertEqual(store_id, "817495")
        stored = json.loads(self.store.get(TOKEN_KEY))
        self.assertEqual(stored["store_id"], "817495")
        body = request.call_args.kwargs["json"]
        self.assertEqual(body["client_secret"], "secret-tiendanube-123456789")
        self.assertNotIn("client_secret", request.call_args.args[0])
        self.assertFalse(request.call_args.kwargs["allow_redirects"])

    def test_rejects_wrong_state_without_exchanging_code(self):
        self.adapter.begin_authorization()
        with (
            patch(
                "roketmonster.modules.sales_channels.infrastructure.tiendanube.requests.post"
            ) as request,
            self.assertRaises(TiendanubeConnectionError),
        ):
            self.adapter.complete_authorization(
                "https://portfolio.example/tiendanube/callback?code=CODE&state=wrong"
            )
        request.assert_not_called()

    def test_rejects_token_without_orders_scope(self):
        authorization_url = self.adapter.begin_authorization()
        state = parse_qs(urlparse(authorization_url).query)["state"][0]
        token = {
            "access_token": "tiendanube-access-token-123456789",
            "scope": "read_products",
            "user_id": "817495",
        }
        callback = f"https://portfolio.example/tiendanube/callback?code=CODE&state={state}"
        with (
            patch(
                "roketmonster.modules.sales_channels.infrastructure.tiendanube.requests.post",
                return_value=response_json(token),
            ),
            self.assertRaisesRegex(TiendanubeConnectionError, "read_orders"),
        ):
            self.adapter.complete_authorization(callback)
        self.assertIsNone(self.store.get(TOKEN_KEY))

    def test_previews_normalizes_and_commits_idempotently(self):
        self.authorize()
        response = response_json([order_payload()], headers={"x-total-count": "51"})
        with patch(
            "roketmonster.modules.sales_channels.infrastructure.tiendanube.requests.get",
            return_value=response,
        ) as request:
            preview = self.service.preview()

        order = preview.orders[0]
        self.assertEqual(order.source_order_id, "871254203")
        self.assertEqual(order.store_id, "817495")
        self.assertEqual(order.customer.name, "Ana Pérez")
        self.assertEqual(order.status, OrderStatus.CONFIRMED)
        self.assertEqual(order.items[0].variant, "Blanca")
        self.assertEqual(order.shipping_total, Decimal("2500"))
        self.assertEqual(order.grand_total, Decimal("13500"))
        self.assertEqual(preview.next_cursor, "2")
        call = request.call_args
        self.assertEqual(call.kwargs["params"]["per_page"], 50)
        self.assertEqual(
            call.kwargs["headers"]["Authorization"],
            "Bearer tiendanube-access-token-123456789",
        )
        self.assertNotIn("access_token", call.kwargs["params"])
        self.assertFalse(call.kwargs["allow_redirects"])

        with self.assertRaises(ChannelConfirmationRequired):
            self.service.commit(preview)
        first = self.service.commit(preview, confirmed=True)
        second = self.service.commit(preview, confirmed=True)
        self.assertEqual(first, second)
        self.assertEqual(len(self.repository.list()), 1)

    def test_missing_read_customers_scope_still_uses_order_contact(self):
        self.authorize()
        order = order_payload()
        order.pop("customer", None)
        with patch(
            "roketmonster.modules.sales_channels.infrastructure.tiendanube.requests.get",
            return_value=response_json([order], headers={"x-total-count": "1"}),
        ):
            preview = self.service.preview()
        self.assertEqual(preview.orders[0].customer.name, "Ana Pérez")

    def test_rate_limit_error_is_sanitized(self):
        self.authorize()
        with (
            patch(
                "roketmonster.modules.sales_channels.infrastructure.tiendanube.requests.get",
                return_value=response_json({}, status=429),
            ),
            self.assertRaisesRegex(TiendanubeConnectionError, "limitó temporalmente"),
        ):
            self.service.preview()

    def test_requires_fixed_https_redirect_and_bounded_cursor(self):
        adapter = TiendanubeAdapter(MemoryCredentialStore())
        with self.assertRaises(TiendanubeConnectionError):
            adapter.configure("123456", "secret-tiendanube-123456", "http://localhost/callback")
        self.authorize()
        with self.assertRaises(TiendanubeConnectionError):
            self.service.preview(cursor="201")


if __name__ == "__main__":
    unittest.main()

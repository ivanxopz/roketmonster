import json
import time
import unittest
from decimal import Decimal
from unittest.mock import Mock, patch
from urllib.parse import parse_qs, urlparse

from requests import HTTPError

from roketmonster.infrastructure.database import create_database_engine, create_session_factory
from roketmonster.modules.orders.domain.models import OrderStatus
from roketmonster.modules.orders.infrastructure.orm import Base
from roketmonster.modules.orders.infrastructure.sqlite_repository import SqliteOrderRepository
from roketmonster.modules.sales_channels.application.jumpseller_sync import JumpsellerSyncService
from roketmonster.modules.sales_channels.application.services import ChannelConfirmationRequired
from roketmonster.modules.sales_channels.infrastructure.jumpseller import (
    TOKEN_KEY,
    JumpsellerAdapter,
    JumpsellerConnectionError,
)
from tests.unit.test_gmail_sync import MemoryCredentialStore


def response_json(payload: object, *, status: int = 200) -> Mock:
    response = Mock()
    response.is_redirect = False
    response.status_code = status
    response.headers = {}
    response.content = json.dumps(payload).encode("utf-8")
    response.json.return_value = payload
    if status >= 400:
        response.raise_for_status.side_effect = HTTPError(response=response)
    else:
        response.raise_for_status.return_value = None
    return response


def order_payload() -> dict:
    return {
        "id": 555001,
        "created_at": "2026-08-06T16:00:00Z",
        "currency": "CLP",
        "subtotal": 12000,
        "shipping": 2500,
        "discount": 0,
        "total": 14500,
        "status_enum": "paid",
        "shipment_status_enum": "unfulfilled",
        "additional_information": "Entregar por la tarde",
        "customer": {
            "email": "ana@example.com",
            "phone": "+56912345678",
            "fullname": "Ana Pérez",
        },
        "products": [
            {
                "id": 10,
                "sku": "TAZA-11",
                "name": "Taza personalizada",
                "qty": 2,
                "price": 6500,
                "discount": 1000,
            }
        ],
    }


class JumpsellerSyncTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_database_engine("sqlite:///:memory:")
        Base.metadata.create_all(self.engine)
        self.repository = SqliteOrderRepository(create_session_factory(self.engine))
        self.store = MemoryCredentialStore()
        self.adapter = JumpsellerAdapter(self.store)
        self.client_id = "a" * 64
        self.client_secret = "b" * 64
        self.adapter.configure(
            self.client_id,
            self.client_secret,
            "https://portfolio.example/jumpseller/callback",
        )
        self.service = JumpsellerSyncService(self.adapter, self.repository)

    def tearDown(self):
        self.engine.dispose()

    def authorize(self) -> None:
        authorization_url = self.adapter.begin_authorization()
        state = parse_qs(urlparse(authorization_url).query)["state"][0]
        callback = f"https://portfolio.example/jumpseller/callback?code=CODE&state={state}"
        token = {
            "access_token": "access-" + "x" * 58,
            "refresh_token": "refresh-" + "y" * 57,
            "expires_in": 3600,
        }
        store = {"store": {"name": "Tienda Demo", "code": "tienda-demo"}}
        with (
            patch(
                "roketmonster.modules.sales_channels.infrastructure.jumpseller.requests.post",
                return_value=response_json(token),
            ),
            patch(
                "roketmonster.modules.sales_channels.infrastructure.jumpseller.requests.get",
                return_value=response_json(store),
            ),
        ):
            self.adapter.complete_authorization(callback)

    def test_oauth_uses_minimum_scopes_and_validates_callback(self):
        authorization_url = self.adapter.begin_authorization()
        parsed = urlparse(authorization_url)
        query = parse_qs(parsed.query)
        self.assertEqual(parsed.hostname, "accounts.jumpseller.com")
        self.assertEqual(query["response_type"], ["code"])
        self.assertEqual(query["scope"], ["read_orders read_store"])
        self.assertNotIn("client_secret", authorization_url)

        callback = (
            f"https://portfolio.example/jumpseller/callback?code=CODE&state={query['state'][0]}"
        )
        token = {
            "access_token": "access-" + "x" * 58,
            "refresh_token": "refresh-" + "y" * 57,
            "expires_in": 3600,
        }
        store = {"store": {"name": "Tienda Demo", "code": "tienda-demo"}}
        with (
            patch(
                "roketmonster.modules.sales_channels.infrastructure.jumpseller.requests.post",
                return_value=response_json(token),
            ) as token_request,
            patch(
                "roketmonster.modules.sales_channels.infrastructure.jumpseller.requests.get",
                return_value=response_json(store),
            ) as store_request,
        ):
            store_code = self.adapter.complete_authorization(callback)

        self.assertEqual(store_code, "tienda-demo")
        stored = json.loads(self.store.get(TOKEN_KEY))
        self.assertEqual(stored["store_code"], "tienda-demo")
        self.assertEqual(
            token_request.call_args.kwargs["data"]["client_secret"], self.client_secret
        )
        self.assertFalse(token_request.call_args.kwargs["allow_redirects"])
        self.assertEqual(
            store_request.call_args.kwargs["headers"]["Authorization"],
            "Bearer " + token["access_token"],
        )

    def test_rejects_wrong_state_without_exchanging_code(self):
        self.adapter.begin_authorization()
        with (
            patch(
                "roketmonster.modules.sales_channels.infrastructure.jumpseller.requests.post"
            ) as request,
            self.assertRaises(JumpsellerConnectionError),
        ):
            self.adapter.complete_authorization(
                "https://portfolio.example/jumpseller/callback?code=CODE&state=wrong"
            )
        request.assert_not_called()

    def test_refreshes_expired_token_and_preserves_store_identity(self):
        self.store.set(
            TOKEN_KEY,
            json.dumps(
                {
                    "access_token": "expired-" + "x" * 32,
                    "refresh_token": "refresh-old-" + "y" * 32,
                    "expires_at": time.time() - 1,
                    "store_code": "tienda-demo",
                }
            ),
        )
        refreshed = {
            "access_token": "access-new-" + "x" * 32,
            "refresh_token": "refresh-new-" + "y" * 32,
            "expires_in": 3600,
        }
        with patch(
            "roketmonster.modules.sales_channels.infrastructure.jumpseller.requests.post",
            return_value=response_json(refreshed),
        ) as request:
            token = self.adapter._access_token()
        self.assertEqual(token["store_code"], "tienda-demo")
        self.assertEqual(
            request.call_args.kwargs["data"]["refresh_token"], "refresh-old-" + "y" * 32
        )

    def test_previews_normalizes_and_commits_idempotently(self):
        self.authorize()
        payload = [{"order": order_payload()}] + [
            {"order": {**order_payload(), "id": 555002 + index}} for index in range(49)
        ]
        with patch(
            "roketmonster.modules.sales_channels.infrastructure.jumpseller.requests.get",
            return_value=response_json(payload),
        ) as request:
            preview = self.service.preview()

        order = preview.orders[0]
        self.assertEqual(order.source_order_id, "555001")
        self.assertEqual(order.store_id, "tienda-demo")
        self.assertEqual(order.customer.name, "Ana Pérez")
        self.assertEqual(order.status, OrderStatus.CONFIRMED)
        self.assertEqual(order.items[0].total, Decimal("11000"))
        self.assertEqual(order.grand_total, Decimal("14500"))
        self.assertEqual(preview.next_cursor, "2")
        call = request.call_args
        self.assertEqual(call.kwargs["params"], {"page": 1, "limit": 50})
        self.assertNotIn("access_token", call.kwargs["params"])
        self.assertFalse(call.kwargs["allow_redirects"])

        with self.assertRaises(ChannelConfirmationRequired):
            self.service.commit(preview)
        first = self.service.commit(preview, confirmed=True)
        second = self.service.commit(preview, confirmed=True)
        self.assertEqual(first, second)
        self.assertEqual(len(self.repository.list()), 50)

    def test_rate_limit_error_is_sanitized(self):
        self.authorize()
        with (
            patch(
                "roketmonster.modules.sales_channels.infrastructure.jumpseller.requests.get",
                return_value=response_json({}, status=429),
            ),
            self.assertRaisesRegex(JumpsellerConnectionError, "limitó temporalmente"),
        ):
            self.service.preview()

    def test_requires_fixed_https_redirect_and_bounded_cursor(self):
        adapter = JumpsellerAdapter(MemoryCredentialStore())
        with self.assertRaises(JumpsellerConnectionError):
            adapter.configure("a" * 64, "b" * 64, "http://localhost/callback")
        self.authorize()
        with self.assertRaises(JumpsellerConnectionError):
            self.service.preview(cursor="10001")


if __name__ == "__main__":
    unittest.main()

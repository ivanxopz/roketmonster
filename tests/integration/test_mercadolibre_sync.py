import json
import tempfile
import time
import unittest
from unittest.mock import Mock, patch
from urllib.parse import parse_qs, urlparse

from roketmonster.infrastructure.database import create_database_engine, create_session_factory
from roketmonster.modules.orders.domain.models import DocumentType, OrderStatus
from roketmonster.modules.orders.infrastructure.orm import Base
from roketmonster.modules.orders.infrastructure.sqlite_repository import SqliteOrderRepository
from roketmonster.modules.sales_channels.application.mercadolibre_sync import (
    MercadoLibreSyncService,
)
from roketmonster.modules.sales_channels.infrastructure.mercadolibre import (
    TOKEN_KEY,
    MercadoLibreAdapter,
    MercadoLibreConnectionError,
)
from tests.unit.test_gmail_sync import MemoryCredentialStore


def response_json(payload: dict, *, status: int = 200) -> Mock:
    response = Mock()
    response.is_redirect = False
    response.content = json.dumps(payload).encode("utf-8")
    response.json.return_value = payload
    if status >= 400:
        from requests import HTTPError

        response.raise_for_status.side_effect = HTTPError(response=response)
    else:
        response.raise_for_status.return_value = None
    return response


def order_payload() -> dict:
    return {
        "id": 2000003508419013,
        "pack_id": 2000000089077943,
        "status": "paid",
        "date_created": "2026-08-06T12:30:00.000-04:00",
        "currency_id": "CLP",
        "total_amount": 15000,
        "buyer": {
            "id": 99,
            "nickname": "ANA99",
            "first_name": "Ana",
            "last_name": "Pérez",
            "email": "ana@example.com",
            "phone": {"number": "+56912345678"},
        },
        "order_items": [
            {
                "item": {
                    "id": "MLC123",
                    "title": "Taza personalizada",
                    "seller_sku": "TAZA-11",
                    "variation_attributes": [{"value_name": "Blanca"}],
                },
                "quantity": 2,
                "unit_price": 7500,
            }
        ],
    }


class MercadoLibreSyncTests(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.engine = create_database_engine("sqlite:///:memory:")
        Base.metadata.create_all(self.engine)
        self.repository = SqliteOrderRepository(create_session_factory(self.engine))
        self.store = MemoryCredentialStore()
        self.adapter = MercadoLibreAdapter(self.store)
        self.adapter.configure(
            "123456789",
            "secret-key-mercadolibre-123456",
            "https://portfolio.example/meli/callback",
        )
        self.service = MercadoLibreSyncService(self.adapter, self.repository)

    def tearDown(self):
        self.engine.dispose()
        self.temporary_directory.cleanup()

    def test_oauth_uses_pkce_state_and_validates_exact_callback(self):
        authorization_url = self.adapter.begin_authorization()
        parsed = urlparse(authorization_url)
        query = parse_qs(parsed.query)

        self.assertEqual(parsed.hostname, "auth.mercadolibre.cl")
        self.assertEqual(query["code_challenge_method"], ["S256"])
        self.assertEqual(query["scope"], ["read offline_access"])
        self.assertNotIn("client_secret", query)

        token = {
            "access_token": "APP_USR-token",
            "refresh_token": "TG-refresh-1",
            "expires_in": 21600,
            "user_id": 555,
        }
        callback = (
            "https://portfolio.example/meli/callback?"
            f"code=AUTH-CODE&state={query['state'][0]}"
        )
        with patch(
            "roketmonster.modules.sales_channels.infrastructure.mercadolibre.requests.post",
            return_value=response_json(token),
        ) as request:
            seller = self.adapter.complete_authorization(callback)

        self.assertEqual(seller, "555")
        self.assertIn("refresh_token", self.store.get(TOKEN_KEY))
        self.assertEqual(
            request.call_args.kwargs["data"]["client_secret"],
            "secret-key-mercadolibre-123456",
        )
        self.assertFalse(request.call_args.kwargs["allow_redirects"])

    def test_rejects_wrong_oauth_state_without_exchanging_code(self):
        self.adapter.begin_authorization()
        with patch(
            "roketmonster.modules.sales_channels.infrastructure.mercadolibre.requests.post"
        ) as request, self.assertRaises(MercadoLibreConnectionError):
            self.adapter.complete_authorization(
                "https://portfolio.example/meli/callback?code=CODE&state=wrong"
            )
        request.assert_not_called()

    def test_rotates_single_use_refresh_token(self):
        self.store.set(
            TOKEN_KEY,
            json.dumps(
                {
                    "access_token": "expired",
                    "refresh_token": "TG-old",
                    "expires_at": time.time() - 1,
                    "user_id": 555,
                }
            ),
        )
        refreshed = {
            "access_token": "new-token",
            "refresh_token": "TG-new",
            "expires_in": 21600,
            "user_id": 555,
        }
        with patch(
            "roketmonster.modules.sales_channels.infrastructure.mercadolibre.requests.post",
            return_value=response_json(refreshed),
        ) as request:
            token = self.adapter._access_token()

        self.assertEqual(token["access_token"], "new-token")
        self.assertEqual(request.call_args.kwargs["data"]["refresh_token"], "TG-old")
        self.assertEqual(json.loads(self.store.get(TOKEN_KEY))["refresh_token"], "TG-new")

    def test_previews_sales_and_available_fiscal_documents(self):
        self.store.set(
            TOKEN_KEY,
            json.dumps(
                {
                    "access_token": "active-token",
                    "refresh_token": "TG-active",
                    "expires_at": time.time() + 3600,
                    "user_id": 555,
                }
            ),
        )
        search = {
            "paging": {"total": 51, "offset": 0, "limit": 50},
            "results": [order_payload()],
        }
        fiscal = {
            "pack_id": 2000000089077943,
            "fiscal_documents": [
                {
                    "id": "fiscal-123",
                    "file_type": "application/pdf",
                    "filename": "factura.pdf",
                }
            ],
        }
        with patch(
            "roketmonster.modules.sales_channels.infrastructure.mercadolibre.requests.get",
            side_effect=[response_json(search), response_json(fiscal)],
        ) as request:
            preview = self.service.preview()

        order = preview.orders[0]
        self.assertEqual(order.source_order_id, "2000003508419013")
        self.assertEqual(order.store_id, "555")
        self.assertEqual(order.status, OrderStatus.PREPARING)
        self.assertEqual(order.items[0].variant, "Blanca")
        self.assertEqual(order.documents[0].document_type, DocumentType.INVOICE)
        self.assertEqual(preview.next_cursor, "1")
        self.assertEqual(
            request.call_args_list[0].kwargs["headers"]["Authorization"],
            "Bearer active-token",
        )
        self.assertNotIn("access_token", request.call_args_list[0].kwargs["params"])

        self.service.commit(preview, confirmed=True)
        self.service.commit(preview, confirmed=True)
        self.assertEqual(len(self.repository.list()), 1)

    def test_requires_fixed_https_redirect_uri(self):
        adapter = MercadoLibreAdapter(MemoryCredentialStore())
        with self.assertRaises(MercadoLibreConnectionError):
            adapter.configure("123456", "secret-key-123456789", "http://localhost/callback")


if __name__ == "__main__":
    unittest.main()

"""Adaptador Mercado Libre con OAuth, PKCE y consultas de solo lectura."""

from __future__ import annotations

import asyncio
import base64
import hashlib
import hmac
import json
import secrets
import threading
import time
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from typing import Any
from urllib.parse import parse_qs, quote, urlencode, urlparse

import requests
from pydantic import ValidationError

from roketmonster.modules.email_ingestion.infrastructure.credential_store import CredentialStore
from roketmonster.modules.orders.domain.models import (
    Customer,
    DocumentType,
    OrderDocument,
    OrderItem,
    OrderStatus,
    SalesOrder,
)
from roketmonster.modules.sales_channels.application.ports import (
    ChannelIssue,
    ConnectionCheck,
    OrderPage,
    SalesChannelAdapter,
)

API_ROOT = "https://api.mercadolibre.com"
AUTHORIZATION_URL = "https://auth.mercadolibre.cl/authorization"
TOKEN_URL = f"{API_ROOT}/oauth/token"
CLIENT_ID_KEY = "mercadolibre-client-id"
CLIENT_SECRET_KEY = "mercadolibre-client-secret"
REDIRECT_URI_KEY = "mercadolibre-redirect-uri"
TOKEN_KEY = "mercadolibre-oauth-token"
MAX_RESPONSE_BYTES = 10 * 1024 * 1024
PAGE_SIZE = 50

STATUS_MAP = {
    "confirmed": OrderStatus.PENDING_REVIEW,
    "payment_required": OrderStatus.PENDING_REVIEW,
    "payment_in_process": OrderStatus.PENDING_REVIEW,
    "partially_paid": OrderStatus.PENDING_REVIEW,
    "paid": OrderStatus.PREPARING,
    "partially_refunded": OrderStatus.PENDING_REVIEW,
    "pending_cancel": OrderStatus.PENDING_REVIEW,
    "cancelled": OrderStatus.CANCELLED,
    "invalid": OrderStatus.CANCELLED,
}


class MercadoLibreConnectionError(RuntimeError):
    """La autorización o consulta a Mercado Libre no pudo completarse."""


class MercadoLibreAdapter(SalesChannelAdapter):
    def __init__(self, credentials: CredentialStore):
        self._credentials = credentials
        self._pending_state: str | None = None
        self._pending_verifier: str | None = None
        self._refresh_lock = threading.Lock()

    @property
    def channel_name(self) -> str:
        return "mercado-libre"

    def configure(self, client_id: str, client_secret: str, redirect_uri: str) -> None:
        application_id = client_id.strip()
        secret = client_secret.strip()
        redirect = redirect_uri.strip()
        parsed = urlparse(redirect)
        if not application_id.isdigit() or len(application_id) < 5:
            raise MercadoLibreConnectionError("App ID de Mercado Libre no es válido.")
        if len(secret) < 16:
            raise MercadoLibreConnectionError("Secret Key de Mercado Libre no es válida.")
        if (
            parsed.scheme != "https"
            or not parsed.hostname
            or parsed.username
            or parsed.password
            or parsed.query
            or parsed.fragment
        ):
            raise MercadoLibreConnectionError("La Redirect URI debe ser una URL HTTPS fija.")
        self._credentials.set(CLIENT_ID_KEY, application_id)
        self._credentials.set(CLIENT_SECRET_KEY, secret)
        self._credentials.set(REDIRECT_URI_KEY, redirect)

    def begin_authorization(self) -> str:
        client_id, _secret, redirect_uri = self._client_configuration()
        self._pending_state = secrets.token_urlsafe(32)
        self._pending_verifier = secrets.token_urlsafe(64)
        challenge = base64.urlsafe_b64encode(
            hashlib.sha256(self._pending_verifier.encode("ascii")).digest()
        ).decode("ascii").rstrip("=")
        query = urlencode(
            {
                "response_type": "code",
                "client_id": client_id,
                "redirect_uri": redirect_uri,
                "state": self._pending_state,
                "scope": "read offline_access",
                "code_challenge": challenge,
                "code_challenge_method": "S256",
            }
        )
        return f"{AUTHORIZATION_URL}?{query}"

    def complete_authorization(self, callback_url: str) -> str:
        if not self._pending_state or not self._pending_verifier:
            raise MercadoLibreConnectionError("Inicie una autorización nueva.")
        _client_id, _secret, redirect_uri = self._client_configuration()
        callback = urlparse(callback_url.strip())
        expected = urlparse(redirect_uri)
        if (callback.scheme, callback.netloc, callback.path) != (
            expected.scheme,
            expected.netloc,
            expected.path,
        ):
            raise MercadoLibreConnectionError("La URL pegada no coincide con la Redirect URI.")
        parameters = parse_qs(callback.query)
        state = parameters.get("state", [""])[0]
        code = parameters.get("code", [""])[0]
        if not hmac.compare_digest(state, self._pending_state) or not code:
            raise MercadoLibreConnectionError(
                "La respuesta OAuth no es válida o no pertenece al flujo."
            )
        verifier = self._pending_verifier
        self._pending_state = None
        self._pending_verifier = None
        token = self._exchange_token(
            {
                "grant_type": "authorization_code",
                "code": code,
                "redirect_uri": redirect_uri,
                "code_verifier": verifier,
            }
        )
        self._store_token(token)
        return str(token.get("user_id") or "Vendedor Mercado Libre")

    def disconnect(self) -> None:
        self._credentials.delete(TOKEN_KEY)
        self._pending_state = None
        self._pending_verifier = None

    def clear_configuration(self) -> None:
        self.disconnect()
        self._credentials.delete(CLIENT_ID_KEY)
        self._credentials.delete(CLIENT_SECRET_KEY)
        self._credentials.delete(REDIRECT_URI_KEY)

    async def test_connection(self) -> ConnectionCheck:
        try:
            profile = await asyncio.to_thread(self._get_json, "/users/me")
            nickname = str(profile.get("nickname") or profile.get("id") or "vendedor")
            return ConnectionCheck(connected=True, message=f"Conectado como {nickname}.")
        except MercadoLibreConnectionError as error:
            return ConnectionCheck(connected=False, message=str(error))

    async def fetch_orders(
        self,
        *,
        updated_since: datetime | None = None,
        cursor: str | None = None,
    ) -> OrderPage:
        try:
            offset = int(cursor or "0")
        except ValueError as error:
            raise MercadoLibreConnectionError("Cursor de Mercado Libre no válido.") from error
        if offset < 0:
            raise MercadoLibreConnectionError("Cursor de Mercado Libre no válido.")
        token = await asyncio.to_thread(self._access_token)
        seller_id = str(token.get("user_id") or "")
        if not seller_id.isdigit():
            raise MercadoLibreConnectionError("El token no contiene un vendedor válido.")
        params: dict[str, str | int] = {
            "seller": seller_id,
            "sort": "date_desc",
            "limit": PAGE_SIZE,
            "offset": offset,
        }
        if updated_since:
            params["order.date_created.from"] = updated_since.astimezone(UTC).isoformat()
        payload = await asyncio.to_thread(self._get_json, "/orders/search", params, token)
        results = payload.get("results") if isinstance(payload, dict) else None
        if not isinstance(results, list):
            raise MercadoLibreConnectionError("Mercado Libre devolvió un formato inesperado.")
        orders: list[SalesOrder] = []
        issues: list[ChannelIssue] = []
        valid_results = [raw for raw in results if isinstance(raw, dict)]
        document_limit = asyncio.Semaphore(5)

        async def load_documents(raw: dict[str, Any]) -> list[OrderDocument]:
            async with document_limit:
                return await asyncio.to_thread(self._fiscal_documents, raw, token)

        document_batches = await asyncio.gather(
            *(load_documents(raw) for raw in valid_results)
        )
        for raw, documents in zip(valid_results, document_batches, strict=True):
            identifier = str(raw.get("id") or "")[:160] or None
            try:
                orders.append(self._normalize_order(raw, seller_id, documents))
            except (ValueError, InvalidOperation, ValidationError, TypeError) as error:
                issues.append(ChannelIssue(source_order_id=identifier, message=str(error)))
        paging_value = payload.get("paging")
        paging: dict[str, Any] = paging_value if isinstance(paging_value, dict) else {}
        total = int(paging.get("total") or len(results))
        next_offset = offset + len(results)
        next_cursor = str(next_offset) if next_offset < total and results else None
        return OrderPage(orders=orders, issues=issues, next_cursor=next_cursor)

    async def fetch_order(self, source_order_id: str) -> SalesOrder | None:
        if not source_order_id.isdigit():
            return None
        token = await asyncio.to_thread(self._access_token)
        try:
            raw = await asyncio.to_thread(self._get_json, f"/orders/{source_order_id}", None, token)
        except MercadoLibreConnectionError:
            return None
        seller_id = str(token.get("user_id") or "")
        documents = await asyncio.to_thread(self._fiscal_documents, raw, token)
        return self._normalize_order(raw, seller_id, documents)

    def _access_token(self) -> dict[str, Any]:
        with self._refresh_lock:
            serialized = self._credentials.get(TOKEN_KEY)
            if not serialized:
                raise MercadoLibreConnectionError("Mercado Libre no está autorizado.")
            try:
                token: dict[str, Any] = json.loads(serialized)
            except (json.JSONDecodeError, TypeError) as error:
                raise MercadoLibreConnectionError("El token almacenado no es válido.") from error
            if float(token.get("expires_at") or 0) > time.time() + 300:
                return token
            refresh_token = str(token.get("refresh_token") or "")
            if not refresh_token:
                raise MercadoLibreConnectionError("Vuelva a autorizar Mercado Libre.")
            refreshed = self._exchange_token(
                {"grant_type": "refresh_token", "refresh_token": refresh_token}
            )
            self._store_token(refreshed)
            return refreshed

    def _exchange_token(self, fields: dict[str, str]) -> dict[str, Any]:
        client_id, client_secret, _redirect_uri = self._client_configuration()
        data = {**fields, "client_id": client_id, "client_secret": client_secret}
        try:
            response = requests.post(
                TOKEN_URL,
                data=data,
                headers={"Accept": "application/json"},
                timeout=20,
                allow_redirects=False,
            )
            response.raise_for_status()
            payload = response.json()
            if not isinstance(payload, dict) or not payload.get("access_token"):
                raise MercadoLibreConnectionError("Mercado Libre no entregó un token válido.")
            return payload
        except MercadoLibreConnectionError:
            raise
        except requests.RequestException as error:
            raise MercadoLibreConnectionError("Mercado Libre rechazó la autorización.") from error

    def _store_token(self, token: dict[str, Any]) -> None:
        safe_token = dict(token)
        safe_token["expires_at"] = time.time() + int(token.get("expires_in") or 0)
        self._credentials.set(TOKEN_KEY, json.dumps(safe_token, separators=(",", ":")))

    def _get_json(
        self,
        path: str,
        params: dict[str, str | int] | None = None,
        token: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        active_token = token or self._access_token()
        if not path.startswith("/") or ".." in path:
            raise MercadoLibreConnectionError("Ruta de Mercado Libre no válida.")
        try:
            response = requests.get(
                f"{API_ROOT}{path}",
                params=params,
                headers={
                    "Authorization": f"Bearer {active_token['access_token']}",
                    "Accept": "application/json",
                },
                timeout=20,
                allow_redirects=False,
            )
            if response.is_redirect:
                raise MercadoLibreConnectionError(
                    "Mercado Libre devolvió una redirección no segura."
                )
            response.raise_for_status()
            if len(response.content) > MAX_RESPONSE_BYTES:
                raise MercadoLibreConnectionError("La respuesta Mercado Libre supera 10 MB.")
            payload = response.json()
            if not isinstance(payload, dict):
                raise MercadoLibreConnectionError("Mercado Libre devolvió un formato inesperado.")
            return payload
        except MercadoLibreConnectionError:
            raise
        except requests.RequestException as error:
            raise MercadoLibreConnectionError("No fue posible consultar Mercado Libre.") from error

    def _fiscal_documents(
        self,
        raw: dict[str, Any],
        token: dict[str, Any],
    ) -> list[OrderDocument]:
        pack_id = raw.get("pack_id") or raw.get("id")
        if not str(pack_id).isdigit():
            return []
        try:
            payload = self._get_json(f"/packs/{pack_id}/fiscal_documents", token=token)
        except MercadoLibreConnectionError:
            return []
        documents: list[OrderDocument] = []
        for document in payload.get("fiscal_documents") or []:
            if not isinstance(document, dict) or document.get("file_type") != "application/pdf":
                continue
            document_id = str(document.get("id") or "")
            if not document_id:
                continue
            documents.append(
                OrderDocument(
                    document_type=DocumentType.INVOICE,
                    external_id=document_id[:160],
                    file_name=str(document.get("filename") or "factura.pdf")[:500],
                    download_url=(
                        f"{API_ROOT}/packs/{pack_id}/fiscal_documents/"
                        f"{quote(document_id, safe='')}"
                    ),
                )
            )
        return documents

    @staticmethod
    def _normalize_order(
        raw: dict[str, Any],
        seller_id: str,
        documents: list[OrderDocument],
    ) -> SalesOrder:
        order_id = str(raw.get("id") or "").strip()
        if not order_id:
            raise ValueError("Venta sin identificador.")
        buyer_value = raw.get("buyer")
        buyer: dict[str, Any] = buyer_value if isinstance(buyer_value, dict) else {}
        name = " ".join(
            part.strip()
            for part in (
                str(buyer.get("first_name") or ""),
                str(buyer.get("last_name") or ""),
            )
            if part.strip()
        )
        items: list[OrderItem] = []
        for line in raw.get("order_items") or []:
            if not isinstance(line, dict):
                continue
            item_value = line.get("item")
            item: dict[str, Any] = item_value if isinstance(item_value, dict) else {}
            quantity = int(line.get("quantity") or 0)
            unit_price = Decimal(str(line.get("unit_price") or "0"))
            if quantity < 1 or unit_price < 0:
                continue
            variations = item.get("variation_attributes") or []
            variant = ", ".join(
                str(attribute.get("value_name") or "")
                for attribute in variations
                if isinstance(attribute, dict) and attribute.get("value_name")
            ) or None
            items.append(
                OrderItem(
                    external_id=str(item.get("id") or "") or None,
                    sku=str(item.get("seller_sku") or item.get("seller_custom_field") or "").strip()
                    or None,
                    name=str(item.get("title") or "Producto Mercado Libre")[:300],
                    variant=variant[:300] if variant else None,
                    quantity=quantity,
                    unit_price=unit_price,
                    total=unit_price * quantity,
                )
            )
        if not items:
            raise ValueError("Venta sin productos válidos.")
        placed_at = datetime.fromisoformat(
            str(raw.get("date_created") or "").replace("Z", "+00:00")
        )
        if placed_at.tzinfo is None:
            placed_at = placed_at.replace(tzinfo=UTC)
        phone_value = buyer.get("phone")
        phone = phone_value.get("number") if isinstance(phone_value, dict) else None
        subtotal = sum((item.total for item in items), Decimal("0"))
        return SalesOrder(
            source="mercado-libre",
            source_order_id=order_id[:160],
            store_id=seller_id[:160],
            status=STATUS_MAP.get(str(raw.get("status") or ""), OrderStatus.PENDING_REVIEW),
            placed_at=placed_at.astimezone(UTC),
            customer=Customer(
                name=(name or str(buyer.get("nickname") or "") or f"Comprador {order_id}")[:200],
                email=str(buyer.get("email") or "").strip() or None,
                phone=str(phone or "").strip()[:50] or None,
            ),
            items=items,
            currency=str(raw.get("currency_id") or "CLP")[:3],
            subtotal=subtotal,
            grand_total=max(Decimal(str(raw.get("total_amount") or subtotal)), Decimal("0")),
            documents=documents,
        )

    def _client_configuration(self) -> tuple[str, str, str]:
        client_id = self._credentials.get(CLIENT_ID_KEY)
        secret = self._credentials.get(CLIENT_SECRET_KEY)
        redirect_uri = self._credentials.get(REDIRECT_URI_KEY)
        if not client_id or not secret or not redirect_uri:
            raise MercadoLibreConnectionError("Primero configure la aplicación Mercado Libre.")
        return client_id, secret, redirect_uri

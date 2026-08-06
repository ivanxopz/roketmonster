"""Adaptador OAuth de solo lectura para Jumpseller API v1."""

from __future__ import annotations

import asyncio
import hmac
import json
import secrets
import threading
import time
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from typing import Any
from urllib.parse import parse_qs, urlencode, urlparse

import requests
from pydantic import ValidationError

from roketmonster.modules.email_ingestion.infrastructure.credential_store import CredentialStore
from roketmonster.modules.orders.domain.models import Customer, OrderItem, OrderStatus, SalesOrder
from roketmonster.modules.sales_channels.application.ports import (
    ChannelIssue,
    ConnectionCheck,
    OrderPage,
    SalesChannelAdapter,
)

API_ROOT = "https://api.jumpseller.com/v1"
AUTHORIZATION_URL = "https://accounts.jumpseller.com/oauth/authorize"
TOKEN_URL = "https://accounts.jumpseller.com/oauth/token"
CLIENT_ID_KEY = "jumpseller-client-id"
CLIENT_SECRET_KEY = "jumpseller-client-secret"
REDIRECT_URI_KEY = "jumpseller-redirect-uri"
TOKEN_KEY = "jumpseller-oauth-token"
MAX_RESPONSE_BYTES = 10 * 1024 * 1024
PAGE_SIZE = 50
MAX_PAGE = 10_000
SCOPES = "read_orders read_store"


class JumpsellerConnectionError(RuntimeError):
    """La autorización o consulta a Jumpseller no pudo completarse."""


class JumpsellerAdapter(SalesChannelAdapter):
    def __init__(self, credentials: CredentialStore):
        self._credentials = credentials
        self._pending_state: str | None = None
        self._refresh_lock = threading.Lock()

    @property
    def channel_name(self) -> str:
        return "jumpseller"

    def configure(self, client_id: str, client_secret: str, redirect_uri: str) -> None:
        application_id = client_id.strip()
        secret = client_secret.strip()
        redirect = self._validate_redirect_uri(redirect_uri)
        if len(application_id) < 20 or any(character.isspace() for character in application_id):
            raise JumpsellerConnectionError("El App ID de Jumpseller no es válido.")
        if len(secret) < 20 or any(character.isspace() for character in secret):
            raise JumpsellerConnectionError("El App Secret de Jumpseller no es válido.")
        self._credentials.set(CLIENT_ID_KEY, application_id)
        self._credentials.set(CLIENT_SECRET_KEY, secret)
        self._credentials.set(REDIRECT_URI_KEY, redirect)

    def begin_authorization(self) -> str:
        client_id, _secret, redirect_uri = self._client_configuration()
        self._pending_state = secrets.token_urlsafe(32)
        query = urlencode(
            {
                "client_id": client_id,
                "redirect_uri": redirect_uri,
                "response_type": "code",
                "scope": SCOPES,
                "state": self._pending_state,
            }
        )
        return f"{AUTHORIZATION_URL}?{query}"

    def complete_authorization(self, callback_url: str) -> str:
        if not self._pending_state:
            raise JumpsellerConnectionError("Inicie una autorización nueva.")
        _client_id, _secret, redirect_uri = self._client_configuration()
        callback = urlparse(callback_url.strip())
        expected = urlparse(redirect_uri)
        if (callback.scheme, callback.netloc, callback.path) != (
            expected.scheme,
            expected.netloc,
            expected.path,
        ):
            raise JumpsellerConnectionError("La URL pegada no coincide con la Redirect URL.")
        parameters = parse_qs(callback.query)
        state = parameters.get("state", [""])[0]
        code = parameters.get("code", [""])[0]
        if not hmac.compare_digest(state, self._pending_state) or not code:
            raise JumpsellerConnectionError("La respuesta OAuth no es válida o fue reutilizada.")
        self._pending_state = None
        token = self._exchange_token(
            {
                "grant_type": "authorization_code",
                "code": code,
                "redirect_uri": redirect_uri,
            }
        )
        store = self._request_json("/store/info.json", token=token)
        store_record = store.get("store") if isinstance(store, dict) else None
        store_code = (
            str(store_record.get("code") or "").strip() if isinstance(store_record, dict) else ""
        )
        if not store_code:
            raise JumpsellerConnectionError("Jumpseller no devolvió una tienda identificable.")
        token["store_code"] = store_code[:160]
        self._store_token(token)
        return store_code[:160]

    def disconnect(self) -> None:
        self._credentials.delete(TOKEN_KEY)
        self._pending_state = None

    def clear_configuration(self) -> None:
        self.disconnect()
        self._credentials.delete(CLIENT_ID_KEY)
        self._credentials.delete(CLIENT_SECRET_KEY)
        self._credentials.delete(REDIRECT_URI_KEY)

    async def test_connection(self) -> ConnectionCheck:
        try:
            payload = await asyncio.to_thread(self._request_json, "/store/info.json")
            store = payload.get("store") if isinstance(payload, dict) else None
            if not isinstance(store, dict):
                raise JumpsellerConnectionError("Jumpseller devolvió una tienda no válida.")
            name = str(store.get("name") or store.get("code") or "tienda")[:160]
            return ConnectionCheck(connected=True, message=f"Conectado a {name}.")
        except JumpsellerConnectionError as error:
            return ConnectionCheck(connected=False, message=str(error))

    async def fetch_orders(
        self,
        *,
        updated_since: datetime | None = None,
        cursor: str | None = None,
    ) -> OrderPage:
        del updated_since  # Jumpseller v1 no ofrece un filtro de actualización para este endpoint.
        page = self._parse_cursor(cursor)
        payload = await asyncio.to_thread(
            self._request_json,
            "/orders.json",
            {"page": page, "limit": PAGE_SIZE},
        )
        if not isinstance(payload, list):
            raise JumpsellerConnectionError("Jumpseller devolvió pedidos en un formato inesperado.")
        orders: list[SalesOrder] = []
        issues: list[ChannelIssue] = []
        for wrapper in payload:
            raw = wrapper.get("order") if isinstance(wrapper, dict) else None
            identifier = str(raw.get("id") or "")[:160] or None if isinstance(raw, dict) else None
            try:
                if not isinstance(raw, dict):
                    raise ValueError("Pedido con estructura no válida.")
                orders.append(self._normalize_order(raw))
            except (ValueError, InvalidOperation, ValidationError, TypeError) as error:
                issues.append(ChannelIssue(source_order_id=identifier, message=str(error)))
        return OrderPage(
            orders=orders,
            issues=issues,
            next_cursor=str(page + 1) if len(payload) == PAGE_SIZE else None,
        )

    async def fetch_order(self, source_order_id: str) -> SalesOrder | None:
        if not source_order_id.isdigit():
            return None
        try:
            payload = await asyncio.to_thread(self._request_json, f"/orders/{source_order_id}.json")
        except JumpsellerConnectionError:
            return None
        raw = payload.get("order") if isinstance(payload, dict) else None
        return self._normalize_order(raw) if isinstance(raw, dict) else None

    def _request_json(
        self,
        path: str,
        params: dict[str, str | int] | None = None,
        *,
        token: dict[str, Any] | None = None,
    ) -> Any:
        active_token = token or self._access_token()
        try:
            response = requests.get(
                f"{API_ROOT}{path}",
                params=params or {},
                headers={
                    "Accept": "application/json",
                    "Authorization": f"Bearer {active_token['access_token']}",
                    "User-Agent": "ROKETMONSTER/0.1",
                },
                timeout=20,
                allow_redirects=False,
            )
            self._validate_response(response)
            return response.json()
        except JumpsellerConnectionError:
            raise
        except requests.HTTPError as error:
            status = error.response.status_code if error.response is not None else 0
            if status in {401, 403}:
                message = "Jumpseller rechazó el token o los permisos de lectura."
            elif status == 429:
                message = "Jumpseller limitó temporalmente las consultas; inténtelo nuevamente."
            else:
                message = f"Jumpseller respondió con error HTTP {status or 'desconocido'}."
            raise JumpsellerConnectionError(message) from error
        except (requests.RequestException, ValueError) as error:
            raise JumpsellerConnectionError("No fue posible comunicarse con Jumpseller.") from error

    def _access_token(self) -> dict[str, Any]:
        with self._refresh_lock:
            token = self._stored_token()
            if float(token.get("expires_at") or 0) > time.time() + 300:
                return token
            refresh_token = str(token.get("refresh_token") or "")
            if not refresh_token:
                raise JumpsellerConnectionError("Vuelva a autorizar Jumpseller.")
            refreshed = self._exchange_token(
                {"grant_type": "refresh_token", "refresh_token": refresh_token}
            )
            refreshed["store_code"] = token["store_code"]
            self._store_token(refreshed)
            return refreshed

    def _exchange_token(self, fields: dict[str, str]) -> dict[str, Any]:
        client_id, client_secret, _redirect_uri = self._client_configuration()
        data = {**fields, "client_id": client_id, "client_secret": client_secret}
        try:
            response = requests.post(
                TOKEN_URL,
                data=data,
                headers={"Accept": "application/json", "User-Agent": "ROKETMONSTER/0.1"},
                timeout=20,
                allow_redirects=False,
            )
            self._validate_response(response)
            payload = response.json()
            if not isinstance(payload, dict):
                raise JumpsellerConnectionError("Jumpseller devolvió un token no válido.")
            access_token = str(payload.get("access_token") or "")
            refresh_token = str(payload.get("refresh_token") or "")
            expires_in = int(payload.get("expires_in") or 0)
            if len(access_token) < 20 or len(refresh_token) < 20 or expires_in < 60:
                raise JumpsellerConnectionError("Jumpseller devolvió credenciales incompletas.")
            return {
                "access_token": access_token,
                "refresh_token": refresh_token,
                "expires_at": time.time() + expires_in,
            }
        except JumpsellerConnectionError:
            raise
        except requests.HTTPError as error:
            raise JumpsellerConnectionError(
                "Jumpseller rechazó el código o refresh token."
            ) from error
        except (requests.RequestException, ValueError) as error:
            raise JumpsellerConnectionError("No fue posible autorizar Jumpseller.") from error

    @staticmethod
    def _validate_response(response: requests.Response) -> None:
        if response.is_redirect:
            raise JumpsellerConnectionError("Jumpseller redirigió la solicitud inesperadamente.")
        response.raise_for_status()
        declared = int(response.headers.get("Content-Length") or 0)
        if declared > MAX_RESPONSE_BYTES or len(response.content) > MAX_RESPONSE_BYTES:
            raise JumpsellerConnectionError("La respuesta Jumpseller supera 10 MB.")

    def _client_configuration(self) -> tuple[str, str, str]:
        client_id = self._credentials.get(CLIENT_ID_KEY)
        client_secret = self._credentials.get(CLIENT_SECRET_KEY)
        redirect_uri = self._credentials.get(REDIRECT_URI_KEY)
        if not client_id or not client_secret or not redirect_uri:
            raise JumpsellerConnectionError("La aplicación Jumpseller no está configurada.")
        return client_id, client_secret, redirect_uri

    def _stored_token(self) -> dict[str, Any]:
        serialized = self._credentials.get(TOKEN_KEY)
        if not serialized:
            raise JumpsellerConnectionError("Jumpseller todavía no está autorizado.")
        try:
            token = json.loads(serialized)
        except (json.JSONDecodeError, TypeError) as error:
            raise JumpsellerConnectionError("El token almacenado no es válido.") from error
        if (
            not isinstance(token, dict)
            or len(str(token.get("access_token") or "")) < 20
            or not str(token.get("store_code") or "").strip()
        ):
            raise JumpsellerConnectionError("Vuelva a autorizar Jumpseller.")
        return token

    def _store_token(self, token: dict[str, Any]) -> None:
        self._credentials.set(TOKEN_KEY, json.dumps(token, separators=(",", ":")))

    @staticmethod
    def _validate_redirect_uri(value: str) -> str:
        raw = value.strip()
        parsed = urlparse(raw)
        if (
            parsed.scheme != "https"
            or not parsed.hostname
            or parsed.username
            or parsed.password
            or parsed.query
            or parsed.fragment
        ):
            raise JumpsellerConnectionError("La Redirect URL debe ser una dirección HTTPS fija.")
        return raw

    @staticmethod
    def _parse_cursor(cursor: str | None) -> int:
        try:
            page = int(cursor or "1")
        except ValueError as error:
            raise JumpsellerConnectionError("El cursor de Jumpseller no es válido.") from error
        if page < 1 or page > MAX_PAGE:
            raise JumpsellerConnectionError("El cursor de Jumpseller no es válido.")
        return page

    def _normalize_order(self, raw: dict[str, Any]) -> SalesOrder:
        order_id = str(raw.get("id") or "").strip()
        if not order_id:
            raise ValueError("Pedido sin identificador.")
        items: list[OrderItem] = []
        for product in raw.get("products") or []:
            if not isinstance(product, dict):
                continue
            quantity = int(product.get("qty") or 0)
            if quantity < 1:
                continue
            price = max(Decimal(str(product.get("price") or "0")), Decimal("0"))
            discount = max(Decimal(str(product.get("discount") or "0")), Decimal("0"))
            items.append(
                OrderItem(
                    external_id=str(product.get("id") or "") or None,
                    sku=str(product.get("sku") or "").strip()[:120] or None,
                    name=str(product.get("name") or "Producto sin nombre")[:300],
                    quantity=quantity,
                    unit_price=price,
                    total=max((price - discount) * quantity, Decimal("0")),
                )
            )
        if not items:
            raise ValueError("Pedido sin productos válidos.")
        customer = raw.get("customer")
        customer_record = customer if isinstance(customer, dict) else {}
        email = str(customer_record.get("email") or "").strip() or None
        name = str(
            customer_record.get("fullname") or email or f"Cliente Jumpseller {order_id}"
        ).strip()
        token = self._stored_token()
        return SalesOrder(
            source=self.channel_name,
            source_order_id=order_id[:160],
            store_id=str(token["store_code"])[:160],
            status=self._status(
                str(raw.get("status_enum") or raw.get("status") or ""),
                str(raw.get("shipment_status_enum") or raw.get("shipment_status") or ""),
            ),
            placed_at=self._parse_datetime(raw.get("created_at")),
            customer=Customer(
                name=name[:200],
                email=email,
                phone=str(customer_record.get("phone") or "").strip()[:50] or None,
            ),
            items=items,
            currency=str(raw.get("currency") or "CLP")[:3],
            subtotal=max(Decimal(str(raw.get("subtotal") or "0")), Decimal("0")),
            shipping_total=max(Decimal(str(raw.get("shipping") or "0")), Decimal("0")),
            discount_total=max(Decimal(str(raw.get("discount") or "0")), Decimal("0")),
            grand_total=max(Decimal(str(raw.get("total") or "0")), Decimal("0")),
            notes=str(raw.get("additional_information") or "").strip()[:4000] or None,
        )

    @staticmethod
    def _parse_datetime(value: Any) -> datetime:
        text = str(value or "").strip()
        if not text:
            raise ValueError("Pedido sin fecha de creación.")
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
        return parsed.replace(tzinfo=UTC) if parsed.tzinfo is None else parsed.astimezone(UTC)

    @staticmethod
    def _status(order_status: str, shipment_status: str) -> OrderStatus:
        status = order_status.casefold().replace(" ", "_")
        shipment = shipment_status.casefold().replace(" ", "_")
        if status in {"canceled", "cancelled", "abandoned"}:
            return OrderStatus.CANCELLED
        if shipment == "delivered":
            return OrderStatus.DELIVERED
        if shipment == "in_transit":
            return OrderStatus.SHIPPED
        if shipment in {"requested", "pickup_available"}:
            return OrderStatus.READY
        if status == "paid":
            return OrderStatus.CONFIRMED
        return OrderStatus.PENDING_REVIEW

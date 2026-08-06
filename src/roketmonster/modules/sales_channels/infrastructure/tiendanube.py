"""Adaptador OAuth de solo lectura para Tiendanube/Nuvemshop API v1."""

from __future__ import annotations

import asyncio
import hmac
import json
import secrets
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

API_ROOT = "https://api.tiendanube.com/v1"
AUTHORIZATION_ROOT = "https://www.tiendanube.com/apps"
TOKEN_URL = "https://www.tiendanube.com/apps/authorize/token"
CLIENT_ID_KEY = "tiendanube-client-id"
CLIENT_SECRET_KEY = "tiendanube-client-secret"
REDIRECT_URI_KEY = "tiendanube-redirect-uri"
TOKEN_KEY = "tiendanube-oauth-token"
MAX_RESPONSE_BYTES = 10 * 1024 * 1024
PAGE_SIZE = 50
USER_AGENT = "ROKETMONSTER (ivanxopz@users.noreply.github.com)"


class TiendanubeConnectionError(RuntimeError):
    """La autorización o consulta a Tiendanube no pudo completarse."""


class TiendanubeAdapter(SalesChannelAdapter):
    def __init__(self, credentials: CredentialStore):
        self._credentials = credentials
        self._pending_state: str | None = None

    @property
    def channel_name(self) -> str:
        return "tiendanube"

    def configure(self, client_id: str, client_secret: str, redirect_uri: str) -> None:
        application_id = client_id.strip()
        secret = client_secret.strip()
        redirect = self._validate_redirect_uri(redirect_uri)
        if not application_id.isdigit() or len(application_id) < 3:
            raise TiendanubeConnectionError("El ID de aplicación no es válido.")
        if len(secret) < 16 or any(character.isspace() for character in secret):
            raise TiendanubeConnectionError("El secreto de aplicación no es válido.")
        self._credentials.set(CLIENT_ID_KEY, application_id)
        self._credentials.set(CLIENT_SECRET_KEY, secret)
        self._credentials.set(REDIRECT_URI_KEY, redirect)

    def begin_authorization(self) -> str:
        client_id, _secret, _redirect = self._client_configuration()
        self._pending_state = secrets.token_urlsafe(32)
        query = urlencode({"state": self._pending_state})
        return f"{AUTHORIZATION_ROOT}/{client_id}/authorize?{query}"

    def complete_authorization(self, callback_url: str) -> str:
        if not self._pending_state:
            raise TiendanubeConnectionError("Inicie una autorización nueva.")
        client_id, client_secret, redirect_uri = self._client_configuration()
        callback = urlparse(callback_url.strip())
        expected = urlparse(redirect_uri)
        if (callback.scheme, callback.netloc, callback.path) != (
            expected.scheme,
            expected.netloc,
            expected.path,
        ):
            raise TiendanubeConnectionError("La URL pegada no coincide con la Redirect URL.")
        parameters = parse_qs(callback.query)
        state = parameters.get("state", [""])[0]
        code = parameters.get("code", [""])[0]
        if not hmac.compare_digest(state, self._pending_state) or not code:
            raise TiendanubeConnectionError("La respuesta OAuth no es válida o fue reutilizada.")
        self._pending_state = None
        payload = self._post_token(
            {
                "client_id": client_id,
                "client_secret": client_secret,
                "grant_type": "authorization_code",
                "code": code,
            }
        )
        access_token = str(payload.get("access_token") or "")
        store_id = str(payload.get("user_id") or payload.get("store_id") or "")
        raw_scope = payload.get("scope")
        scopes = (
            {part.strip() for part in raw_scope.replace(",", " ").split()}
            if isinstance(raw_scope, str)
            else set()
        )
        if len(access_token) < 20 or not store_id.isdigit():
            raise TiendanubeConnectionError("Tiendanube devolvió credenciales incompletas.")
        if "read_orders" not in scopes and "write_orders" not in scopes:
            raise TiendanubeConnectionError("La aplicación no recibió el permiso read_orders.")
        self._credentials.set(
            TOKEN_KEY,
            json.dumps(
                {"access_token": access_token, "store_id": store_id, "scope": sorted(scopes)},
                separators=(",", ":"),
            ),
        )
        return store_id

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
            store, _headers = await asyncio.to_thread(self._get_json, "/store")
            if not isinstance(store, dict):
                raise TiendanubeConnectionError("Tiendanube devolvió una tienda no válida.")
            raw_name = store.get("name")
            if isinstance(raw_name, dict):
                name = next((str(value) for value in raw_name.values() if value), "tienda")
            else:
                name = str(raw_name or store.get("id") or "tienda")
            return ConnectionCheck(connected=True, message=f"Conectado a {name[:160]}.")
        except TiendanubeConnectionError as error:
            return ConnectionCheck(connected=False, message=str(error))

    async def fetch_orders(
        self,
        *,
        updated_since: datetime | None = None,
        cursor: str | None = None,
    ) -> OrderPage:
        page = self._parse_cursor(cursor)
        params: dict[str, str | int] = {"page": page, "per_page": PAGE_SIZE, "status": "any"}
        if updated_since:
            params["updated_at_min"] = (
                updated_since.astimezone(UTC).isoformat().replace("+00:00", "Z")
            )
        payload, headers = await asyncio.to_thread(self._get_json, "/orders", params)
        if not isinstance(payload, list):
            raise TiendanubeConnectionError("Tiendanube devolvió pedidos en un formato inesperado.")
        orders: list[SalesOrder] = []
        issues: list[ChannelIssue] = []
        for raw in payload:
            identifier = (
                str(raw.get("id") or raw.get("number") or "")[:160] or None
                if isinstance(raw, dict)
                else None
            )
            try:
                if not isinstance(raw, dict):
                    raise ValueError("Pedido con estructura no válida.")
                orders.append(self._normalize_order(raw))
            except (ValueError, InvalidOperation, ValidationError, TypeError) as error:
                issues.append(ChannelIssue(source_order_id=identifier, message=str(error)))
        total = self._total_count(headers)
        has_next = page * PAGE_SIZE < total if total is not None else len(payload) == PAGE_SIZE
        return OrderPage(
            orders=orders,
            issues=issues,
            next_cursor=str(page + 1) if has_next else None,
        )

    async def fetch_order(self, source_order_id: str) -> SalesOrder | None:
        if not source_order_id.isdigit():
            return None
        try:
            payload, _headers = await asyncio.to_thread(
                self._get_json, f"/orders/{source_order_id}"
            )
        except TiendanubeConnectionError:
            return None
        return self._normalize_order(payload) if isinstance(payload, dict) else None

    def _get_json(
        self,
        path: str,
        params: dict[str, str | int] | None = None,
    ) -> tuple[Any, requests.structures.CaseInsensitiveDict[str]]:
        token = self._token()
        store_id = str(token["store_id"])
        try:
            response = requests.get(
                f"{API_ROOT}/{store_id}{path}",
                params=params or {},
                headers={
                    "Accept": "application/json",
                    "Authorization": f"Bearer {token['access_token']}",
                    "User-Agent": USER_AGENT,
                },
                timeout=20,
                allow_redirects=False,
            )
            self._validate_response(response)
            return response.json(), response.headers
        except TiendanubeConnectionError:
            raise
        except requests.HTTPError as error:
            status = error.response.status_code if error.response is not None else 0
            if status in {401, 403}:
                message = "Tiendanube rechazó el token o el permiso read_orders."
            elif status == 429:
                message = "Tiendanube limitó temporalmente las consultas; inténtelo nuevamente."
            else:
                message = f"Tiendanube respondió con error HTTP {status or 'desconocido'}."
            raise TiendanubeConnectionError(message) from error
        except (requests.RequestException, ValueError) as error:
            raise TiendanubeConnectionError("No fue posible comunicarse con Tiendanube.") from error

    def _post_token(self, fields: dict[str, str]) -> dict[str, Any]:
        try:
            response = requests.post(
                TOKEN_URL,
                json=fields,
                headers={"Accept": "application/json", "User-Agent": USER_AGENT},
                timeout=20,
                allow_redirects=False,
            )
            self._validate_response(response)
            payload = response.json()
            if not isinstance(payload, dict):
                raise TiendanubeConnectionError("Tiendanube devolvió un token no válido.")
            return payload
        except TiendanubeConnectionError:
            raise
        except requests.HTTPError as error:
            raise TiendanubeConnectionError(
                "Tiendanube rechazó el código de autorización."
            ) from error
        except (requests.RequestException, ValueError) as error:
            raise TiendanubeConnectionError("No fue posible autorizar Tiendanube.") from error

    @staticmethod
    def _validate_response(response: requests.Response) -> None:
        if response.is_redirect:
            raise TiendanubeConnectionError("Tiendanube redirigió la solicitud inesperadamente.")
        response.raise_for_status()
        declared = int(response.headers.get("Content-Length") or 0)
        if declared > MAX_RESPONSE_BYTES or len(response.content) > MAX_RESPONSE_BYTES:
            raise TiendanubeConnectionError("La respuesta Tiendanube supera 10 MB.")

    def _client_configuration(self) -> tuple[str, str, str]:
        client_id = self._credentials.get(CLIENT_ID_KEY)
        client_secret = self._credentials.get(CLIENT_SECRET_KEY)
        redirect_uri = self._credentials.get(REDIRECT_URI_KEY)
        if not client_id or not client_secret or not redirect_uri:
            raise TiendanubeConnectionError("La aplicación Tiendanube no está configurada.")
        return client_id, client_secret, redirect_uri

    def _token(self) -> dict[str, Any]:
        serialized = self._credentials.get(TOKEN_KEY)
        if not serialized:
            raise TiendanubeConnectionError("Tiendanube todavía no está autorizada.")
        try:
            token = json.loads(serialized)
        except (json.JSONDecodeError, TypeError) as error:
            raise TiendanubeConnectionError("El token almacenado no es válido.") from error
        if (
            not isinstance(token, dict)
            or len(str(token.get("access_token") or "")) < 20
            or not str(token.get("store_id") or "").isdigit()
        ):
            raise TiendanubeConnectionError("Vuelva a autorizar Tiendanube.")
        return token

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
            raise TiendanubeConnectionError("La Redirect URL debe ser una dirección HTTPS fija.")
        return raw

    @staticmethod
    def _parse_cursor(cursor: str | None) -> int:
        try:
            page = int(cursor or "1")
        except ValueError as error:
            raise TiendanubeConnectionError("El cursor de Tiendanube no es válido.") from error
        if page < 1 or page > 200:
            raise TiendanubeConnectionError("El cursor de Tiendanube no es válido.")
        return page

    @staticmethod
    def _total_count(headers: requests.structures.CaseInsensitiveDict[str]) -> int | None:
        raw = headers.get("x-total-count")
        if raw is None:
            return None
        try:
            return max(int(raw), 0)
        except ValueError as error:
            raise TiendanubeConnectionError("Tiendanube devolvió paginación no válida.") from error

    def _normalize_order(self, raw: dict[str, Any]) -> SalesOrder:
        order_id = str(raw.get("id") or "").strip()
        if not order_id:
            raise ValueError("Pedido sin identificador.")
        items: list[OrderItem] = []
        for product in raw.get("products") or []:
            if not isinstance(product, dict):
                continue
            quantity = int(product.get("quantity") or 0)
            if quantity < 1:
                continue
            price = max(Decimal(str(product.get("price") or "0")), Decimal("0"))
            variant_values = product.get("variant_values")
            variant = self._variant_text(variant_values)
            items.append(
                OrderItem(
                    external_id=str(product.get("id") or "") or None,
                    sku=str(product.get("sku") or "").strip()[:120] or None,
                    name=str(product.get("name") or "Producto sin nombre")[:300],
                    variant=variant[:300] or None,
                    quantity=quantity,
                    unit_price=price,
                    total=price * quantity,
                )
            )
        if not items:
            raise ValueError("Pedido sin productos válidos.")
        customer = raw.get("customer")
        customer_record = customer if isinstance(customer, dict) else {}
        email = str(raw.get("contact_email") or customer_record.get("email") or "").strip() or None
        name = str(
            raw.get("contact_name")
            or customer_record.get("name")
            or raw.get("billing_name")
            or email
            or f"Cliente Tiendanube {raw.get('number') or order_id}"
        ).strip()
        subtotal = max(Decimal(str(raw.get("subtotal") or "0")), Decimal("0"))
        discount = max(Decimal(str(raw.get("discount") or "0")), Decimal("0"))
        total = max(Decimal(str(raw.get("total") or subtotal)), Decimal("0"))
        shipping = max(total - subtotal + discount, Decimal("0"))
        token = self._token()
        return SalesOrder(
            source=self.channel_name,
            source_order_id=order_id[:160],
            store_id=str(token["store_id"]),
            status=self._status(
                str(raw.get("status") or ""),
                str(raw.get("payment_status") or ""),
                str(raw.get("shipping_status") or ""),
            ),
            placed_at=self._parse_datetime(raw.get("created_at")),
            customer=Customer(
                name=name[:200],
                email=email,
                phone=str(
                    raw.get("contact_phone")
                    or customer_record.get("phone")
                    or raw.get("billing_phone")
                    or ""
                ).strip()[:50]
                or None,
            ),
            items=items,
            currency=str(raw.get("currency") or "CLP")[:3],
            subtotal=subtotal,
            shipping_total=shipping,
            discount_total=discount,
            grand_total=total,
            notes=str(raw.get("note") or raw.get("owner_note") or "").strip()[:4000] or None,
        )

    @staticmethod
    def _variant_text(value: Any) -> str:
        if not isinstance(value, list):
            return ""
        parts: list[str] = []
        for item in value:
            if isinstance(item, dict):
                text = str(item.get("value") or item.get("value_name") or item.get("name") or "")
            else:
                text = str(item)
            if text.strip():
                parts.append(text.strip())
        return ", ".join(parts)

    @staticmethod
    def _parse_datetime(value: Any) -> datetime:
        text = str(value or "").strip()
        if not text:
            raise ValueError("Pedido sin fecha de creación.")
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
        return parsed.replace(tzinfo=UTC) if parsed.tzinfo is None else parsed.astimezone(UTC)

    @staticmethod
    def _status(order_status: str, payment_status: str, shipping_status: str) -> OrderStatus:
        if order_status.casefold() == "cancelled" or payment_status.casefold() in {
            "refunded",
            "voided",
        }:
            return OrderStatus.CANCELLED
        shipping = shipping_status.casefold()
        if shipping == "delivered":
            return OrderStatus.DELIVERED
        if shipping == "shipped":
            return OrderStatus.SHIPPED
        if shipping in {"partially_packed", "partially_fulfilled"}:
            return OrderStatus.PREPARING
        if payment_status.casefold() in {"paid", "partially_paid", "authorized"}:
            return OrderStatus.CONFIRMED
        return OrderStatus.PENDING_REVIEW

"""Adaptador de solo lectura para WooCommerce REST API v3."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from typing import Any
from urllib.parse import urlparse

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

URL_KEY = "woocommerce-site-url"
CONSUMER_KEY = "woocommerce-consumer-key"
CONSUMER_SECRET = "woocommerce-consumer-secret"
MAX_RESPONSE_BYTES = 10 * 1024 * 1024
PAGE_SIZE = 50

STATUS_MAP = {
    "pending": OrderStatus.PENDING_REVIEW,
    "on-hold": OrderStatus.PENDING_REVIEW,
    "processing": OrderStatus.PREPARING,
    "completed": OrderStatus.DELIVERED,
    "cancelled": OrderStatus.CANCELLED,
    "refunded": OrderStatus.CANCELLED,
    "failed": OrderStatus.CANCELLED,
    "trash": OrderStatus.CANCELLED,
}


class WooCommerceConnectionError(RuntimeError):
    """La tienda WooCommerce no pudo consultarse de forma segura."""


class WooCommerceAdapter(SalesChannelAdapter):
    def __init__(self, credentials: CredentialStore):
        self._credentials = credentials

    @property
    def channel_name(self) -> str:
        return "woocommerce"

    def configure(self, site_url: str, consumer_key: str, consumer_secret: str) -> None:
        base_url = self._validate_site_url(site_url)
        key = consumer_key.strip()
        secret = consumer_secret.strip()
        if not key.startswith("ck_") or len(key) < 20:
            raise WooCommerceConnectionError("Consumer Key no tiene el formato ck_ esperado.")
        if not secret.startswith("cs_") or len(secret) < 20:
            raise WooCommerceConnectionError("Consumer Secret no tiene el formato cs_ esperado.")
        self._credentials.set(URL_KEY, base_url)
        self._credentials.set(CONSUMER_KEY, key)
        self._credentials.set(CONSUMER_SECRET, secret)

    def disconnect(self) -> None:
        self._credentials.delete(URL_KEY)
        self._credentials.delete(CONSUMER_KEY)
        self._credentials.delete(CONSUMER_SECRET)

    def configured_site(self) -> str | None:
        return self._credentials.get(URL_KEY)

    async def test_connection(self) -> ConnectionCheck:
        try:
            await asyncio.to_thread(self._request_orders, page=1, per_page=1)
            return ConnectionCheck(connected=True, message="WooCommerce respondió correctamente.")
        except WooCommerceConnectionError as error:
            return ConnectionCheck(connected=False, message=str(error))

    async def fetch_orders(
        self,
        *,
        updated_since: datetime | None = None,
        cursor: str | None = None,
    ) -> OrderPage:
        try:
            page_number = int(cursor or "1")
        except ValueError as error:
            raise WooCommerceConnectionError("El cursor de WooCommerce no es válido.") from error
        if page_number < 1:
            raise WooCommerceConnectionError("El cursor de WooCommerce no es válido.")
        payload, total_pages = await asyncio.to_thread(
            self._request_orders,
            page=page_number,
            per_page=PAGE_SIZE,
            updated_since=updated_since,
        )
        orders: list[SalesOrder] = []
        issues: list[ChannelIssue] = []
        for raw in payload:
            identifier = str(raw.get("id") or raw.get("number") or "")[:160] or None
            try:
                orders.append(self._normalize_order(raw))
            except (ValueError, InvalidOperation, ValidationError, TypeError) as error:
                issues.append(ChannelIssue(source_order_id=identifier, message=str(error)))
        next_cursor = str(page_number + 1) if page_number < total_pages else None
        return OrderPage(orders=orders, issues=issues, next_cursor=next_cursor)

    async def fetch_order(self, source_order_id: str) -> SalesOrder | None:
        payload, _ = await asyncio.to_thread(
            self._request_orders,
            page=1,
            per_page=1,
            include=source_order_id,
        )
        return self._normalize_order(payload[0]) if payload else None

    def _request_orders(
        self,
        *,
        page: int,
        per_page: int,
        updated_since: datetime | None = None,
        include: str | None = None,
    ) -> tuple[list[dict[str, Any]], int]:
        base_url, key, secret = self._configuration()
        params: dict[str, str | int] = {
            "page": page,
            "per_page": per_page,
            "orderby": "date",
            "order": "desc",
            "status": "any",
        }
        if updated_since:
            params["after"] = updated_since.astimezone(UTC).isoformat().replace("+00:00", "Z")
        if include:
            if not include.isdigit():
                return [], 1
            params["include"] = include
        try:
            response = requests.get(
                f"{base_url}/wp-json/wc/v3/orders",
                params=params,
                auth=(key, secret),
                headers={"Accept": "application/json", "User-Agent": "ROKETMONSTER/0.1"},
                timeout=20,
                allow_redirects=False,
            )
            if response.is_redirect:
                raise WooCommerceConnectionError(
                    "La tienda redirigió la solicitud; configure su URL HTTPS final."
                )
            response.raise_for_status()
            declared = int(response.headers.get("Content-Length") or 0)
            if declared > MAX_RESPONSE_BYTES or len(response.content) > MAX_RESPONSE_BYTES:
                raise WooCommerceConnectionError("La respuesta WooCommerce supera 10 MB.")
            payload = response.json()
            if not isinstance(payload, list):
                raise WooCommerceConnectionError("WooCommerce devolvió un formato inesperado.")
            total_pages = max(1, int(response.headers.get("X-WP-TotalPages") or 1))
            return payload, total_pages
        except WooCommerceConnectionError:
            raise
        except requests.HTTPError as error:
            status = error.response.status_code if error.response is not None else 0
            message = "WooCommerce rechazó las credenciales." if status in {401, 403} else (
                f"WooCommerce respondió con error HTTP {status or 'desconocido'}."
            )
            raise WooCommerceConnectionError(message) from error
        except (requests.RequestException, ValueError) as error:
            raise WooCommerceConnectionError(
                "No fue posible comunicarse con WooCommerce."
            ) from error

    def _configuration(self) -> tuple[str, str, str]:
        url = self._credentials.get(URL_KEY)
        key = self._credentials.get(CONSUMER_KEY)
        secret = self._credentials.get(CONSUMER_SECRET)
        if not url or not key or not secret:
            raise WooCommerceConnectionError("WooCommerce todavía no está configurado.")
        return url, key, secret

    @staticmethod
    def _validate_site_url(value: str) -> str:
        raw = value.strip().rstrip("/")
        parsed = urlparse(raw)
        if (
            parsed.scheme != "https"
            or not parsed.hostname
            or parsed.username
            or parsed.password
            or parsed.query
            or parsed.fragment
        ):
            raise WooCommerceConnectionError("Use la URL HTTPS limpia de la tienda.")
        return raw

    def _normalize_order(self, raw: dict[str, Any]) -> SalesOrder:
        order_id = str(raw.get("id") or raw.get("number") or "").strip()
        if not order_id:
            raise ValueError("Pedido sin identificador.")
        raw_billing = raw.get("billing")
        billing: dict[str, Any] = raw_billing if isinstance(raw_billing, dict) else {}
        name = " ".join(
            part.strip()
            for part in (str(billing.get("first_name") or ""), str(billing.get("last_name") or ""))
            if part.strip()
        )
        email = str(billing.get("email") or "").strip() or None
        items: list[OrderItem] = []
        for line in raw.get("line_items") or []:
            if not isinstance(line, dict):
                continue
            quantity = int(line.get("quantity") or 0)
            if quantity < 1:
                continue
            total = Decimal(str(line.get("total") or "0"))
            price = Decimal(str(line.get("price") or total / quantity))
            items.append(
                OrderItem(
                    external_id=str(line.get("id") or "") or None,
                    sku=str(line.get("sku") or "").strip() or None,
                    name=str(line.get("name") or "Producto sin nombre")[:300],
                    quantity=quantity,
                    unit_price=max(price, Decimal("0")),
                    total=max(total, Decimal("0")),
                )
            )
        if not items:
            raise ValueError("Pedido sin productos válidos.")
        placed_at = self._parse_datetime(raw.get("date_created_gmt"))
        subtotal = sum((item.total for item in items), Decimal("0"))
        store_url = self._credentials.get(URL_KEY) or ""
        store_id = urlparse(store_url).hostname
        return SalesOrder(
            source=self.channel_name,
            source_order_id=order_id[:160],
            store_id=store_id,
            status=STATUS_MAP.get(str(raw.get("status") or ""), OrderStatus.PENDING_REVIEW),
            placed_at=placed_at,
            customer=Customer(
                name=(name or email or f"Cliente WooCommerce {order_id}")[:200],
                email=email,
                phone=str(billing.get("phone") or "").strip()[:50] or None,
            ),
            items=items,
            currency=str(raw.get("currency") or "CLP")[:3],
            subtotal=max(subtotal, Decimal("0")),
            shipping_total=max(Decimal(str(raw.get("shipping_total") or "0")), Decimal("0")),
            discount_total=max(Decimal(str(raw.get("discount_total") or "0")), Decimal("0")),
            grand_total=max(Decimal(str(raw.get("total") or subtotal)), Decimal("0")),
            documents=self._documents(raw, store_url),
            notes=str(raw.get("customer_note") or "").strip()[:4000] or None,
        )

    @staticmethod
    def _parse_datetime(value: Any) -> datetime:
        text = str(value or "").strip()
        if not text:
            raise ValueError("Pedido sin fecha de creación.")
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
        return parsed.replace(tzinfo=UTC) if parsed.tzinfo is None else parsed.astimezone(UTC)

    @staticmethod
    def _documents(raw: dict[str, Any], store_url: str) -> list[OrderDocument]:
        store_host = urlparse(store_url).hostname
        documents: list[OrderDocument] = []
        keywords = ("invoice", "factura", "boleta", "receipt", "comprobante")
        for metadata in raw.get("meta_data") or []:
            if not isinstance(metadata, dict):
                continue
            key = str(metadata.get("key") or "").casefold()
            value = metadata.get("value")
            if not any(keyword in key for keyword in keywords) or not isinstance(value, str):
                continue
            parsed = urlparse(value)
            if parsed.scheme != "https" or parsed.hostname != store_host:
                continue
            document_type = DocumentType.INVOICE if any(
                word in key for word in ("invoice", "factura")
            ) else DocumentType.RECEIPT
            documents.append(
                OrderDocument(
                    document_type=document_type,
                    external_id=str(metadata.get("id") or "") or None,
                    file_name=value.rsplit("/", 1)[-1][:500] or None,
                    download_url=value,
                )
            )
        return documents

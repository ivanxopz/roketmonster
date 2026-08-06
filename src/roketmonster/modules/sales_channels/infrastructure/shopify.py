"""Adaptador de solo lectura para Shopify Admin GraphQL."""

from __future__ import annotations

import asyncio
import re
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from typing import Any
from urllib.parse import urlparse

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

API_VERSION = "2026-07"
DOMAIN_KEY = "shopify-shop-domain"
TOKEN_KEY = "shopify-admin-access-token"
MAX_RESPONSE_BYTES = 10 * 1024 * 1024
PAGE_SIZE = 50
MAX_CURSOR_LENGTH = 1000
SHOP_HOST = re.compile(
    r"^[a-z0-9][a-z0-9-]{0,61}[a-z0-9]\.myshopify\.com$|^[a-z0-9]\.myshopify\.com$"
)

ORDERS_QUERY = """
query RoketmonsterOrders($first: Int!, $after: String, $query: String) {
  orders(first: $first, after: $after, query: $query, sortKey: UPDATED_AT, reverse: true) {
    nodes {
      legacyResourceId name createdAt email phone note
      displayFinancialStatus displayFulfillmentStatus
      currentSubtotalPriceSet { shopMoney { amount currencyCode } }
      currentShippingPriceSet { shopMoney { amount currencyCode } }
      currentTotalDiscountsSet { shopMoney { amount currencyCode } }
      currentTotalPriceSet { shopMoney { amount currencyCode } }
      customer { displayName }
      lineItems(first: 100) {
        nodes {
          id name sku quantity currentQuantity variantTitle
          originalUnitPriceSet { shopMoney { amount currencyCode } }
          discountedTotalSet { shopMoney { amount currencyCode } }
        }
        pageInfo { hasNextPage }
      }
    }
    pageInfo { hasNextPage endCursor }
  }
}
"""

ORDER_QUERY = """
query RoketmonsterOrder($id: ID!) {
  order(id: $id) {
    legacyResourceId name createdAt email phone note
    displayFinancialStatus displayFulfillmentStatus
    currentSubtotalPriceSet { shopMoney { amount currencyCode } }
    currentShippingPriceSet { shopMoney { amount currencyCode } }
    currentTotalDiscountsSet { shopMoney { amount currencyCode } }
    currentTotalPriceSet { shopMoney { amount currencyCode } }
    customer { displayName }
    lineItems(first: 100) {
      nodes {
        id name sku quantity currentQuantity variantTitle
        originalUnitPriceSet { shopMoney { amount currencyCode } }
        discountedTotalSet { shopMoney { amount currencyCode } }
      }
      pageInfo { hasNextPage }
    }
  }
}
"""


class ShopifyConnectionError(RuntimeError):
    """La tienda Shopify no pudo consultarse de forma segura."""


class ShopifyAdapter(SalesChannelAdapter):
    def __init__(self, credentials: CredentialStore):
        self._credentials = credentials

    @property
    def channel_name(self) -> str:
        return "shopify"

    def configure(self, shop_domain: str, access_token: str) -> None:
        domain = self._validate_domain(shop_domain)
        token = access_token.strip()
        if len(token) < 20 or any(character.isspace() for character in token):
            raise ShopifyConnectionError("El token de acceso de Shopify no es válido.")
        self._credentials.set(DOMAIN_KEY, domain)
        self._credentials.set(TOKEN_KEY, token)

    def disconnect(self) -> None:
        self._credentials.delete(DOMAIN_KEY)
        self._credentials.delete(TOKEN_KEY)

    def configured_shop(self) -> str | None:
        return self._credentials.get(DOMAIN_KEY)

    async def test_connection(self) -> ConnectionCheck:
        try:
            payload = await asyncio.to_thread(
                self._graphql,
                "query RoketmonsterShop { shop { name myshopifyDomain } }",
                {},
            )
            shop = payload.get("shop")
            if not isinstance(shop, dict):
                raise ShopifyConnectionError("Shopify devolvió una tienda no válida.")
            name = str(shop.get("name") or shop.get("myshopifyDomain") or "tienda")[:160]
            return ConnectionCheck(connected=True, message=f"Conectado a {name}.")
        except ShopifyConnectionError as error:
            return ConnectionCheck(connected=False, message=str(error))

    async def fetch_orders(
        self,
        *,
        updated_since: datetime | None = None,
        cursor: str | None = None,
    ) -> OrderPage:
        clean_cursor = self._validate_cursor(cursor)
        search = None
        if updated_since:
            timestamp = updated_since.astimezone(UTC).isoformat().replace("+00:00", "Z")
            search = f"updated_at:>='{timestamp}'"
        payload = await asyncio.to_thread(
            self._graphql,
            ORDERS_QUERY,
            {"first": PAGE_SIZE, "after": clean_cursor, "query": search},
        )
        connection = payload.get("orders")
        if not isinstance(connection, dict):
            raise ShopifyConnectionError("Shopify devolvió pedidos en un formato inesperado.")
        orders: list[SalesOrder] = []
        issues: list[ChannelIssue] = []
        nodes = connection.get("nodes")
        if not isinstance(nodes, list):
            raise ShopifyConnectionError("Shopify devolvió pedidos en un formato inesperado.")
        for raw in nodes:
            identifier = (
                str(raw.get("legacyResourceId") or raw.get("name") or "")[:160] or None
                if isinstance(raw, dict)
                else None
            )
            try:
                if not isinstance(raw, dict):
                    raise ValueError("Pedido con estructura no válida.")
                orders.append(self._normalize_order(raw))
            except (ValueError, InvalidOperation, ValidationError, TypeError) as error:
                issues.append(ChannelIssue(source_order_id=identifier, message=str(error)))
        page_info = connection.get("pageInfo")
        next_cursor = None
        if isinstance(page_info, dict) and page_info.get("hasNextPage"):
            candidate = page_info.get("endCursor")
            next_cursor = self._validate_cursor(str(candidate)) if candidate else None
        return OrderPage(orders=orders, issues=issues, next_cursor=next_cursor)

    async def fetch_order(self, source_order_id: str) -> SalesOrder | None:
        if not source_order_id.isdigit():
            return None
        payload = await asyncio.to_thread(
            self._graphql,
            ORDER_QUERY,
            {"id": f"gid://shopify/Order/{source_order_id}"},
        )
        raw = payload.get("order")
        return self._normalize_order(raw) if isinstance(raw, dict) else None

    def _graphql(self, query: str, variables: dict[str, Any]) -> dict[str, Any]:
        domain, token = self._configuration()
        try:
            response = requests.post(
                f"https://{domain}/admin/api/{API_VERSION}/graphql.json",
                json={"query": query, "variables": variables},
                headers={
                    "Accept": "application/json",
                    "Content-Type": "application/json",
                    "User-Agent": "ROKETMONSTER/0.1",
                    "X-Shopify-Access-Token": token,
                },
                timeout=20,
                allow_redirects=False,
            )
            if response.is_redirect:
                raise ShopifyConnectionError("Shopify redirigió la solicitud de forma inesperada.")
            response.raise_for_status()
            declared = int(response.headers.get("Content-Length") or 0)
            if declared > MAX_RESPONSE_BYTES or len(response.content) > MAX_RESPONSE_BYTES:
                raise ShopifyConnectionError("La respuesta Shopify supera 10 MB.")
            body = response.json()
            if not isinstance(body, dict):
                raise ShopifyConnectionError("Shopify devolvió una respuesta no válida.")
            errors = body.get("errors")
            if isinstance(errors, list) and errors:
                raise ShopifyConnectionError(self._graphql_error(errors))
            data = body.get("data")
            if not isinstance(data, dict):
                raise ShopifyConnectionError("Shopify no devolvió datos utilizables.")
            return data
        except ShopifyConnectionError:
            raise
        except requests.HTTPError as error:
            status = error.response.status_code if error.response is not None else 0
            message = (
                "Shopify rechazó el token o sus permisos."
                if status in {401, 403}
                else f"Shopify respondió con error HTTP {status or 'desconocido'}."
            )
            raise ShopifyConnectionError(message) from error
        except (requests.RequestException, ValueError) as error:
            raise ShopifyConnectionError("No fue posible comunicarse con Shopify.") from error

    def _configuration(self) -> tuple[str, str]:
        domain = self._credentials.get(DOMAIN_KEY)
        token = self._credentials.get(TOKEN_KEY)
        if not domain or not token:
            raise ShopifyConnectionError("Shopify todavía no está configurado.")
        return domain, token

    @staticmethod
    def _validate_domain(value: str) -> str:
        raw = value.strip().lower().rstrip("/")
        parsed = urlparse(raw if "://" in raw else f"https://{raw}")
        host = parsed.hostname or ""
        if (
            parsed.scheme != "https"
            or parsed.username
            or parsed.password
            or parsed.port
            or parsed.path not in {"", "/"}
            or parsed.query
            or parsed.fragment
            or not SHOP_HOST.fullmatch(host)
        ):
            raise ShopifyConnectionError("Use únicamente el dominio tienda.myshopify.com.")
        return host

    @staticmethod
    def _validate_cursor(cursor: str | None) -> str | None:
        if cursor is None:
            return None
        if not cursor or len(cursor) > MAX_CURSOR_LENGTH or any(ord(char) < 32 for char in cursor):
            raise ShopifyConnectionError("El cursor de Shopify no es válido.")
        return cursor

    @staticmethod
    def _graphql_error(errors: list[Any]) -> str:
        messages = [str(item.get("message") or "") for item in errors if isinstance(item, dict)]
        joined = " ".join(messages).casefold()
        if "access denied" in joined or "permission" in joined:
            return "Shopify requiere el permiso read_orders y acceso a los datos solicitados."
        if "throttled" in joined:
            return "Shopify limitó temporalmente las consultas; inténtelo nuevamente."
        return "Shopify rechazó la consulta GraphQL."

    def _normalize_order(self, raw: dict[str, Any]) -> SalesOrder:
        order_id = str(raw.get("legacyResourceId") or "").strip()
        if not order_id:
            raise ValueError("Pedido sin identificador.")
        line_items = raw.get("lineItems")
        if not isinstance(line_items, dict):
            raise ValueError("Pedido sin detalle de productos.")
        page_info = line_items.get("pageInfo")
        if isinstance(page_info, dict) and page_info.get("hasNextPage"):
            raise ValueError("Pedido omitido: contiene más de 100 líneas y requiere revisión.")
        items: list[OrderItem] = []
        nodes = line_items.get("nodes")
        if not isinstance(nodes, list):
            raise ValueError("Pedido sin detalle de productos.")
        for line in nodes:
            if not isinstance(line, dict):
                continue
            quantity = int(line.get("currentQuantity") or line.get("quantity") or 0)
            if quantity < 1:
                continue
            total = self._money(line.get("discountedTotalSet"))
            unit_price = self._money(line.get("originalUnitPriceSet"))
            items.append(
                OrderItem(
                    external_id=str(line.get("id") or "") or None,
                    sku=str(line.get("sku") or "").strip()[:120] or None,
                    name=str(line.get("name") or "Producto sin nombre")[:300],
                    variant=str(line.get("variantTitle") or "").strip()[:300] or None,
                    quantity=quantity,
                    unit_price=max(unit_price, Decimal("0")),
                    total=max(total, Decimal("0")),
                )
            )
        if not items:
            raise ValueError("Pedido sin productos vigentes.")
        customer = raw.get("customer")
        customer_name = (
            str(customer.get("displayName") or "").strip() if isinstance(customer, dict) else ""
        )
        email = str(raw.get("email") or "").strip() or None
        financial = str(raw.get("displayFinancialStatus") or "").upper()
        fulfillment = str(raw.get("displayFulfillmentStatus") or "").upper()
        total_money = self._money_record(raw.get("currentTotalPriceSet"))
        currency = str(total_money.get("currencyCode") or "CLP")[:3]
        return SalesOrder(
            source=self.channel_name,
            source_order_id=order_id[:160],
            store_id=self._credentials.get(DOMAIN_KEY),
            status=self._status(financial, fulfillment),
            placed_at=self._parse_datetime(raw.get("createdAt")),
            customer=Customer(
                name=(customer_name or email or f"Cliente Shopify {raw.get('name') or order_id}")[
                    :200
                ],
                email=email,
                phone=str(raw.get("phone") or "").strip()[:50] or None,
            ),
            items=items,
            currency=currency,
            subtotal=self._money(raw.get("currentSubtotalPriceSet")),
            shipping_total=self._money(raw.get("currentShippingPriceSet")),
            discount_total=self._money(raw.get("currentTotalDiscountsSet")),
            grand_total=self._money(raw.get("currentTotalPriceSet")),
            notes=str(raw.get("note") or "").strip()[:4000] or None,
        )

    @staticmethod
    def _money(value: Any) -> Decimal:
        record = ShopifyAdapter._money_record(value)
        return max(Decimal(str(record.get("amount") or "0")), Decimal("0"))

    @staticmethod
    def _money_record(value: Any) -> dict[str, Any]:
        if not isinstance(value, dict):
            return {}
        money = value.get("shopMoney")
        return money if isinstance(money, dict) else {}

    @staticmethod
    def _parse_datetime(value: Any) -> datetime:
        text = str(value or "").strip()
        if not text:
            raise ValueError("Pedido sin fecha de creación.")
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
        return parsed.replace(tzinfo=UTC) if parsed.tzinfo is None else parsed.astimezone(UTC)

    @staticmethod
    def _status(financial: str, fulfillment: str) -> OrderStatus:
        if financial in {"VOIDED", "REFUNDED"}:
            return OrderStatus.CANCELLED
        if fulfillment == "FULFILLED":
            return OrderStatus.SHIPPED
        if fulfillment in {"IN_PROGRESS", "PARTIALLY_FULFILLED", "ON_HOLD", "SCHEDULED"}:
            return OrderStatus.PREPARING
        if financial in {"PAID", "PARTIALLY_PAID", "AUTHORIZED"}:
            return OrderStatus.CONFIRMED
        return OrderStatus.PENDING_REVIEW

"""Casos de uso para previsualizar, validar y confirmar pedidos importados."""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from roketmonster.modules.imports.application.ports import (
    OrderTemplateWriter,
    TabularData,
    TabularReader,
)
from roketmonster.modules.imports.domain.models import (
    ImportField,
    ImportIssue,
    ImportPreview,
    ImportValidation,
)
from roketmonster.modules.orders.application.repositories import OrderRepository
from roketmonster.modules.orders.domain.models import (
    Customer,
    OrderItem,
    OrderStatus,
    SalesOrder,
)


class ImportConfirmationRequired(RuntimeError):
    """La operación necesita confirmación explícita del usuario."""


class InvalidImport(RuntimeError):
    """No se puede persistir una importación con errores."""


REQUIRED_FIELDS = {
    ImportField.ORDER_ID,
    ImportField.PLACED_AT,
    ImportField.CUSTOMER_NAME,
    ImportField.PRODUCT_NAME,
    ImportField.QUANTITY,
}

ALIASES: dict[ImportField, set[str]] = {
    ImportField.ORDER_ID: {
        "pedido",
        "id pedido",
        "numero pedido",
        "n pedido",
        "order id",
        "order number",
    },
    ImportField.PLACED_AT: {"fecha", "fecha pedido", "created at", "order date"},
    ImportField.CUSTOMER_NAME: {"cliente", "nombre cliente", "customer", "customer name"},
    ImportField.CUSTOMER_EMAIL: {"correo", "email", "customer email"},
    ImportField.CUSTOMER_PHONE: {"telefono", "fono", "phone", "customer phone"},
    ImportField.PRODUCT_NAME: {"producto", "nombre producto", "product", "item name"},
    ImportField.SKU: {"sku", "codigo", "codigo producto"},
    ImportField.QUANTITY: {"cantidad", "unidades", "quantity", "qty"},
    ImportField.UNIT_PRICE: {"precio", "precio unitario", "unit price"},
    ImportField.LINE_TOTAL: {"total linea", "subtotal linea", "line total"},
    ImportField.CURRENCY: {"moneda", "currency"},
    ImportField.STATUS: {"estado", "status"},
    ImportField.STORE_ID: {"tienda", "store", "store id"},
    ImportField.NOTES: {"notas", "observaciones", "notes"},
}

STATUS_ALIASES = {
    "borrador": OrderStatus.DRAFT,
    "pendiente": OrderStatus.PENDING_REVIEW,
    "confirmado": OrderStatus.CONFIRMED,
    "preparando": OrderStatus.PREPARING,
    "listo": OrderStatus.READY,
    "enviado": OrderStatus.SHIPPED,
    "entregado": OrderStatus.DELIVERED,
    "cancelado": OrderStatus.CANCELLED,
}


@dataclass
class _OrderDraft:
    source_order_id: str
    store_id: str | None
    placed_at: datetime
    customer: Customer
    status: OrderStatus
    currency: str
    notes: str | None
    items: list[OrderItem] = field(default_factory=list)


class OrderImportService:
    def __init__(
        self,
        reader: TabularReader,
        repository: OrderRepository,
        template_writer: OrderTemplateWriter | None = None,
    ):
        self._reader = reader
        self._repository = repository
        self._template_writer = template_writer

    def create_template(self, path: Path) -> Path:
        if self._template_writer is None:
            raise RuntimeError("El generador de plantillas no está disponible.")
        return self._template_writer.write(path)

    def preview(self, path: Path, *, sample_size: int = 5) -> ImportPreview:
        if sample_size < 1 or sample_size > 20:
            raise ValueError("sample_size debe estar entre 1 y 20.")
        data = self._reader.read(path)
        return ImportPreview(
            file_name=path.name,
            headers=list(data.headers),
            row_count=len(data.rows),
            sample_rows=[self._display_row(row) for row in data.rows[:sample_size]],
            suggested_mapping=self.suggest_mapping(data.headers),
        )

    @staticmethod
    def suggest_mapping(headers: tuple[str, ...]) -> dict[ImportField, str]:
        normalized_headers = [(_normalize(header), header) for header in headers]
        mapping: dict[ImportField, str] = {}
        used_headers: set[str] = set()
        for field_name, aliases in ALIASES.items():
            match = next(
                (
                    header
                    for normalized, header in normalized_headers
                    if normalized in aliases and header not in used_headers
                ),
                None,
            )
            if match is not None:
                mapping[field_name] = match
                used_headers.add(match)
        return mapping

    def validate(
        self,
        path: Path,
        *,
        mapping: dict[ImportField, str],
        source: str = "spreadsheet",
        default_store_id: str | None = None,
        default_currency: str = "CLP",
    ) -> ImportValidation:
        data = self._reader.read(path)
        mapping_issues = self._validate_mapping(data, mapping)
        if mapping_issues:
            return ImportValidation(source_rows=len(data.rows), orders=[], issues=mapping_issues)

        drafts: dict[tuple[str, str], _OrderDraft] = {}
        issues: list[ImportIssue] = []
        for row_number, row in enumerate(data.rows, start=2):
            try:
                draft, item = self._parse_row(
                    row,
                    mapping=mapping,
                    default_store_id=default_store_id,
                    default_currency=default_currency,
                )
                key = (draft.store_id or "default", draft.source_order_id)
                existing = drafts.get(key)
                if existing is None:
                    drafts[key] = draft
                    existing = draft
                elif not self._same_order(existing, draft):
                    raise ValueError("Los datos generales difieren de otra fila del mismo pedido.")
                existing.items.append(item)
            except (ValueError, InvalidOperation, ValidationError) as error:
                issues.append(ImportIssue(row_number=row_number, message=str(error)))

        orders = [self._build_order(source, draft) for draft in drafts.values()]
        existing_order_ids = [
            order.source_order_id
            for order in orders
            if self._repository.get(
                source=order.source,
                source_order_id=order.source_order_id,
                store_id=order.store_id,
            )
            is not None
        ]
        return ImportValidation(
            source_rows=len(data.rows),
            orders=orders,
            issues=issues,
            existing_order_ids=existing_order_ids,
        )

    def commit(self, validation: ImportValidation, *, confirmed: bool = False) -> list[int]:
        if not confirmed:
            raise ImportConfirmationRequired("Confirme la vista previa antes de importar.")
        if not validation.is_valid:
            raise InvalidImport("Corrija todos los errores antes de importar.")
        return self._repository.save_many(validation.orders)

    @staticmethod
    def _validate_mapping(data: TabularData, mapping: dict[ImportField, str]) -> list[ImportIssue]:
        issues: list[ImportIssue] = []
        missing = REQUIRED_FIELDS - mapping.keys()
        if missing:
            names = ", ".join(sorted(field_name.value for field_name in missing))
            issues.append(ImportIssue(message=f"Faltan campos obligatorios: {names}."))
        if ImportField.UNIT_PRICE not in mapping and ImportField.LINE_TOTAL not in mapping:
            issues.append(ImportIssue(message="Debe mapear unit_price o line_total."))
        unknown = set(mapping.values()) - set(data.headers)
        if unknown:
            issues.append(
                ImportIssue(message=f"Columnas inexistentes: {', '.join(sorted(unknown))}.")
            )
        duplicated = sorted(
            {header for header in mapping.values() if list(mapping.values()).count(header) > 1}
        )
        if duplicated:
            issues.append(
                ImportIssue(
                    message=(
                        "Estas columnas están asignadas más de una vez: "
                        f"{', '.join(duplicated)}. Abre las opciones avanzadas para corregirlas."
                    )
                )
            )
        return issues

    def _parse_row(
        self,
        row: dict[str, Any],
        *,
        mapping: dict[ImportField, str],
        default_store_id: str | None,
        default_currency: str,
    ) -> tuple[_OrderDraft, OrderItem]:
        def value(field_name: ImportField) -> Any:
            return row.get(mapping[field_name]) if field_name in mapping else None

        order_id = _text(value(ImportField.ORDER_ID), "order_id")
        product_name = _text(value(ImportField.PRODUCT_NAME), "product_name")
        quantity = _positive_integer(value(ImportField.QUANTITY))
        raw_total = value(ImportField.LINE_TOTAL)
        raw_unit_price = value(ImportField.UNIT_PRICE)
        if raw_unit_price not in {None, ""}:
            unit_price = _decimal(raw_unit_price)
            total = _decimal(raw_total) if raw_total not in {None, ""} else unit_price * quantity
        else:
            total = _decimal(raw_total)
            unit_price = total / quantity

        store_id = _optional_text(value(ImportField.STORE_ID)) or default_store_id
        currency = (_optional_text(value(ImportField.CURRENCY)) or default_currency).upper()
        status = _status(value(ImportField.STATUS))
        customer = Customer(
            name=_text(value(ImportField.CUSTOMER_NAME), "customer_name"),
            email=_optional_text(value(ImportField.CUSTOMER_EMAIL)),
            phone=_optional_text(value(ImportField.CUSTOMER_PHONE)),
        )
        item = OrderItem(
            sku=_optional_text(value(ImportField.SKU)),
            name=product_name,
            quantity=quantity,
            unit_price=unit_price,
            total=total,
        )
        draft = _OrderDraft(
            source_order_id=order_id,
            store_id=store_id,
            placed_at=_datetime(value(ImportField.PLACED_AT)),
            customer=customer,
            status=status,
            currency=currency,
            notes=_optional_text(value(ImportField.NOTES)),
        )
        return draft, item

    @staticmethod
    def _same_order(left: _OrderDraft, right: _OrderDraft) -> bool:
        return (
            left.placed_at == right.placed_at
            and left.customer == right.customer
            and left.status == right.status
            and left.currency == right.currency
            and left.notes == right.notes
        )

    @staticmethod
    def _build_order(source: str, draft: _OrderDraft) -> SalesOrder:
        subtotal = sum((item.total for item in draft.items), start=Decimal("0"))
        return SalesOrder(
            source=source,
            source_order_id=draft.source_order_id,
            store_id=draft.store_id,
            status=draft.status,
            placed_at=draft.placed_at,
            customer=draft.customer,
            items=draft.items,
            currency=draft.currency,
            subtotal=subtotal,
            grand_total=subtotal,
            notes=draft.notes,
        )

    @staticmethod
    def _display_row(row: dict[str, Any]) -> dict[str, str | int | float | None]:
        return {
            key: value if isinstance(value, (str, int, float)) or value is None else str(value)
            for key, value in row.items()
        }


class ManualOrderService:
    """Registra un pedido digitado usando el mismo dominio y confirmación."""

    def __init__(self, repository: OrderRepository):
        self._repository = repository

    def register(self, order: SalesOrder, *, confirmed: bool = False) -> int:
        if not confirmed:
            raise ImportConfirmationRequired("Confirme el pedido antes de registrarlo.")
        return self._repository.save(order)


def _normalize(value: str) -> str:
    decomposed = unicodedata.normalize("NFKD", value.casefold().strip())
    plain = "".join(character for character in decomposed if not unicodedata.combining(character))
    return re.sub(r"[^a-z0-9]+", " ", plain).strip()


def _optional_text(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _text(value: Any, field_name: str) -> str:
    result = _optional_text(value)
    if result is None:
        raise ValueError(f"{field_name} es obligatorio.")
    return result


def _positive_integer(value: Any) -> int:
    number = _decimal(value)
    if number != number.to_integral_value() or number <= 0:
        raise ValueError("quantity debe ser un entero mayor que cero.")
    return int(number)


def _decimal(value: Any) -> Decimal:
    if value is None or str(value).strip() == "":
        raise ValueError("Falta un valor numérico obligatorio.")
    if isinstance(value, (int, float, Decimal)):
        number = Decimal(str(value))
    else:
        cleaned = re.sub(r"[^0-9,.-]", "", str(value).strip())
        if "," in cleaned and "." in cleaned:
            if cleaned.rfind(",") > cleaned.rfind("."):
                cleaned = cleaned.replace(".", "").replace(",", ".")
            else:
                cleaned = cleaned.replace(",", "")
        elif "," in cleaned:
            decimals = len(cleaned) - cleaned.rfind(",") - 1
            cleaned = cleaned.replace(",", "." if decimals <= 2 else "")
        elif cleaned.count(".") == 1 and len(cleaned) - cleaned.rfind(".") - 1 == 3:
            cleaned = cleaned.replace(".", "")
        number = Decimal(cleaned)
    if not number.is_finite() or number < 0:
        raise ValueError("Los montos deben ser números positivos.")
    return number


def _datetime(value: Any) -> datetime:
    if isinstance(value, datetime):
        parsed = value
    elif isinstance(value, date):
        parsed = datetime.combine(value, datetime.min.time())
    else:
        text = _text(value, "placed_at")
        for format_name in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d", "%d/%m/%Y %H:%M", "%d/%m/%Y"):
            try:
                parsed = datetime.strptime(text, format_name)
                break
            except ValueError:
                continue
        else:
            try:
                parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
            except ValueError as error:
                raise ValueError("placed_at tiene un formato de fecha inválido.") from error
    return parsed.replace(tzinfo=UTC) if parsed.tzinfo is None else parsed


def _status(value: Any) -> OrderStatus:
    text = _optional_text(value)
    if text is None:
        return OrderStatus.PENDING_REVIEW
    normalized = _normalize(text).replace(" ", "_")
    if normalized in STATUS_ALIASES:
        return STATUS_ALIASES[normalized]
    try:
        return OrderStatus(normalized)
    except ValueError as error:
        raise ValueError(f"Estado no reconocido: {text}.") from error

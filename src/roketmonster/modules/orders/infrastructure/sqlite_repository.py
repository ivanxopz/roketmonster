"""Adaptador SQLAlchemy compatible con SQLite para pedidos."""

from __future__ import annotations

import builtins
from collections import defaultdict
from datetime import UTC, datetime

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload, sessionmaker

from roketmonster.modules.orders.application.repositories import OrderRepository
from roketmonster.modules.orders.domain.models import (
    Customer,
    DocumentType,
    OrderDocument,
    OrderEvent,
    OrderItem,
    OrderStatus,
    SalesOrder,
)
from roketmonster.modules.orders.infrastructure.orm import (
    CustomerRecord,
    OrderDocumentRecord,
    OrderEventRecord,
    OrderItemRecord,
    OrderRecord,
    SalesSourceRecord,
)


def _store_id(value: str | None) -> str:
    return value or "default"


EXISTENCE_BATCH_SIZE = 500


class SqliteOrderRepository(OrderRepository):
    def __init__(self, session_factory: sessionmaker[Session]):
        self._session_factory = session_factory

    def save(self, order: SalesOrder) -> int:
        with self._session_factory.begin() as session:
            return self._save(session, order)

    def save_many(self, orders: list[SalesOrder]) -> list[int]:
        with self._session_factory.begin() as session:
            existing = self._find_many_records(session, orders)
            customers = self._find_many_customers(session, orders)
            for source in {order.source for order in orders}:
                self._ensure_source(session, source)

            records: list[OrderRecord] = []
            for order in orders:
                key = (order.source, _store_id(order.store_id), order.source_order_id)
                record = existing.get(key)
                if record is None:
                    email = order.customer.email.lower() if order.customer.email else None
                    customer = customers.get(email) if email else None
                    if customer is None:
                        customer = CustomerRecord(
                            name=order.customer.name,
                            email=email,
                            phone=order.customer.phone,
                        )
                        session.add(customer)
                        if email:
                            customers[email] = customer
                    else:
                        self._update_customer(customer, order.customer)
                    record = OrderRecord(
                        source_key=order.source,
                        store_id=_store_id(order.store_id),
                        source_order_id=order.source_order_id,
                        customer=customer,
                        status=order.status.value,
                        placed_at=order.placed_at,
                        currency=order.currency,
                        subtotal=order.subtotal,
                        shipping_total=order.shipping_total,
                        discount_total=order.discount_total,
                        grand_total=order.grand_total,
                        notes=order.notes,
                    )
                    record.events.append(
                        OrderEventRecord(
                            event_type="order_created",
                            occurred_at=datetime.now(UTC),
                            new_status=order.status.value,
                        )
                    )
                    session.add(record)
                    existing[key] = record
                else:
                    previous_status = record.status
                    details_changed = self._details_changed(record, order)
                    self._update_customer(record.customer, order.customer)
                    self._update_order(record, order)
                    if previous_status != order.status.value:
                        record.events.append(
                            OrderEventRecord(
                                event_type="status_changed",
                                occurred_at=datetime.now(UTC),
                                previous_status=previous_status,
                                new_status=order.status.value,
                                message="Estado actualizado durante sincronización.",
                            )
                        )
                    if details_changed:
                        record.events.append(
                            OrderEventRecord(
                                event_type="details_updated",
                                occurred_at=datetime.now(UTC),
                                message="Datos del pedido actualizados.",
                            )
                        )
                record.items = [self._item_record(item) for item in order.items]
                record.documents = [self._document_record(document) for document in order.documents]
                records.append(record)

            session.flush()
            return [record.id for record in records]

    def existing_order_ids(self, orders: list[SalesOrder]) -> list[str]:
        groups: dict[tuple[str, str], list[str]] = defaultdict(list)
        for order in orders:
            groups[(order.source, _store_id(order.store_id))].append(order.source_order_id)

        existing: set[tuple[str, str, str]] = set()
        with self._session_factory() as session:
            for (source, store_id), order_ids in groups.items():
                unique_ids = list(dict.fromkeys(order_ids))
                for start in range(0, len(unique_ids), EXISTENCE_BATCH_SIZE):
                    batch = unique_ids[start : start + EXISTENCE_BATCH_SIZE]
                    statement = select(OrderRecord.source_order_id).where(
                        OrderRecord.source_key == source,
                        OrderRecord.store_id == store_id,
                        OrderRecord.source_order_id.in_(batch),
                    )
                    existing.update(
                        (source, store_id, source_order_id)
                        for source_order_id in session.scalars(statement)
                    )

        return [
            order.source_order_id
            for order in orders
            if (order.source, _store_id(order.store_id), order.source_order_id) in existing
        ]

    @staticmethod
    def _find_many_records(
        session: Session, orders: list[SalesOrder]
    ) -> dict[tuple[str, str, str], OrderRecord]:
        groups: dict[tuple[str, str], set[str]] = defaultdict(set)
        for order in orders:
            groups[(order.source, _store_id(order.store_id))].add(order.source_order_id)
        records: dict[tuple[str, str, str], OrderRecord] = {}
        for (source, store_id), order_ids in groups.items():
            statement = (
                select(OrderRecord)
                .where(
                    OrderRecord.source_key == source,
                    OrderRecord.store_id == store_id,
                    OrderRecord.source_order_id.in_(order_ids),
                )
                .options(
                    selectinload(OrderRecord.customer),
                    selectinload(OrderRecord.items),
                    selectinload(OrderRecord.documents),
                )
            )
            for record in session.scalars(statement):
                records[(record.source_key, record.store_id, record.source_order_id)] = record
        return records

    @staticmethod
    def _find_many_customers(
        session: Session, orders: list[SalesOrder]
    ) -> dict[str, CustomerRecord]:
        emails = {
            order.customer.email.lower() for order in orders if order.customer.email is not None
        }
        if not emails:
            return {}
        statement = select(CustomerRecord).where(CustomerRecord.email.in_(emails))
        return {
            record.email: record
            for record in session.scalars(statement)
            if record.email is not None
        }

    def _save(self, session: Session, order: SalesOrder) -> int:
        record = self._find_record(
            session,
            source=order.source,
            source_order_id=order.source_order_id,
            store_id=order.store_id,
        )
        if record is None:
            self._ensure_source(session, order.source)
            customer = self._find_or_create_customer(session, order.customer)
            record = OrderRecord(
                source_key=order.source,
                store_id=_store_id(order.store_id),
                source_order_id=order.source_order_id,
                customer=customer,
                status=order.status.value,
                placed_at=order.placed_at,
                currency=order.currency,
                subtotal=order.subtotal,
                shipping_total=order.shipping_total,
                discount_total=order.discount_total,
                grand_total=order.grand_total,
                notes=order.notes,
            )
            session.add(record)
            session.flush()
            record.events.append(
                OrderEventRecord(
                    event_type="order_created",
                    occurred_at=datetime.now(UTC),
                    new_status=order.status.value,
                )
            )
        else:
            previous_status = record.status
            details_changed = self._details_changed(record, order)
            self._update_customer(record.customer, order.customer)
            self._update_order(record, order)
            if previous_status != order.status.value:
                record.events.append(
                    OrderEventRecord(
                        event_type="status_changed",
                        occurred_at=datetime.now(UTC),
                        previous_status=previous_status,
                        new_status=order.status.value,
                        message="Estado actualizado durante sincronización.",
                    )
                )
            if details_changed:
                record.events.append(
                    OrderEventRecord(
                        event_type="details_updated",
                        occurred_at=datetime.now(UTC),
                        message="Datos del pedido actualizados.",
                    )
                )

        record.items = [self._item_record(item) for item in order.items]
        record.documents = [self._document_record(document) for document in order.documents]
        session.flush()
        return record.id

    def get(
        self, *, source: str, source_order_id: str, store_id: str | None = None
    ) -> SalesOrder | None:
        with self._session_factory() as session:
            record = self._find_record(
                session,
                source=source,
                source_order_id=source_order_id,
                store_id=store_id,
                eager=True,
            )
            return self._to_domain(record) if record else None

    def list(self, *, limit: int = 100, offset: int = 0) -> list[SalesOrder]:
        return self.search(limit=limit, offset=offset)

    def search(
        self,
        *,
        query: str = "",
        status: OrderStatus | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> builtins.list[SalesOrder]:
        if limit < 1 or limit > 1000 or offset < 0:
            raise ValueError("limit debe estar entre 1 y 1000 y offset no puede ser negativo.")

        with self._session_factory() as session:
            statement = select(OrderRecord).where(OrderRecord.archived_at.is_(None))
            normalized_query = query.strip()
            if normalized_query:
                escaped = self._escape_like(normalized_query)
                pattern = f"%{escaped}%"
                statement = (
                    statement.join(OrderRecord.customer)
                    .outerjoin(OrderRecord.items)
                    .where(
                        or_(
                            OrderRecord.source_order_id.ilike(pattern, escape="\\"),
                            CustomerRecord.name.ilike(pattern, escape="\\"),
                            CustomerRecord.email.ilike(pattern, escape="\\"),
                            CustomerRecord.phone.ilike(pattern, escape="\\"),
                            OrderItemRecord.name.ilike(pattern, escape="\\"),
                            OrderItemRecord.sku.ilike(pattern, escape="\\"),
                        )
                    )
                    .distinct()
                )
            if status is not None:
                statement = statement.where(OrderRecord.status == status.value)
            statement = (
                statement.options(
                    selectinload(OrderRecord.customer),
                    selectinload(OrderRecord.items),
                    selectinload(OrderRecord.documents),
                )
                .order_by(OrderRecord.placed_at.desc(), OrderRecord.id.desc())
                .limit(limit)
                .offset(offset)
            )
            return [self._to_domain(record) for record in session.scalars(statement)]

    def count_by_status(self) -> dict[OrderStatus, int]:
        counts = {status: 0 for status in OrderStatus}
        with self._session_factory() as session:
            statement = (
                select(OrderRecord.status, func.count(OrderRecord.id))
                .where(OrderRecord.archived_at.is_(None))
                .group_by(OrderRecord.status)
            )
            for status, count in session.execute(statement):
                counts[OrderStatus(status)] = count
        return counts

    def archive_many(self, orders: list[SalesOrder], *, archived_at: datetime) -> int:
        if not orders:
            return 0
        with self._session_factory.begin() as session:
            records = self._find_many_records(session, orders)
            archived = 0
            for order in orders:
                key = (order.source, _store_id(order.store_id), order.source_order_id)
                record = records.get(key)
                if record is None or record.archived_at is not None:
                    continue
                record.archived_at = archived_at
                record.events.append(
                    OrderEventRecord(
                        event_type="order_archived",
                        occurred_at=archived_at,
                        previous_status=record.status,
                        message="Pedido respaldado en Excel y retirado del panel.",
                    )
                )
                archived += 1
            return archived

    def update_status(
        self,
        *,
        source: str,
        source_order_id: str,
        status: OrderStatus,
        store_id: str | None = None,
        message: str | None = None,
    ) -> bool:
        with self._session_factory.begin() as session:
            record = self._find_record(
                session,
                source=source,
                source_order_id=source_order_id,
                store_id=store_id,
            )
            if record is None:
                return False
            if record.status == status.value:
                return True

            previous = record.status
            record.status = status.value
            record.events.append(
                OrderEventRecord(
                    event_type="status_changed",
                    occurred_at=datetime.now(UTC),
                    previous_status=previous,
                    new_status=status.value,
                    message=message,
                )
            )
            return True

    def history(
        self,
        *,
        source: str,
        source_order_id: str,
        store_id: str | None = None,
    ) -> builtins.list[OrderEvent]:
        with self._session_factory() as session:
            record = self._find_record(
                session,
                source=source,
                source_order_id=source_order_id,
                store_id=store_id,
            )
            if record is None:
                return []

            statement = (
                select(OrderEventRecord)
                .where(OrderEventRecord.order_id == record.id)
                .order_by(OrderEventRecord.occurred_at, OrderEventRecord.id)
            )
            return [
                OrderEvent(
                    event_type=event.event_type,
                    occurred_at=event.occurred_at,
                    previous_status=(
                        OrderStatus(event.previous_status) if event.previous_status else None
                    ),
                    new_status=OrderStatus(event.new_status) if event.new_status else None,
                    message=event.message,
                )
                for event in session.scalars(statement)
            ]

    @staticmethod
    def _find_record(
        session: Session,
        *,
        source: str,
        source_order_id: str,
        store_id: str | None,
        eager: bool = False,
    ) -> OrderRecord | None:
        statement = select(OrderRecord).where(
            OrderRecord.source_key == source.strip().lower().replace(" ", "-"),
            OrderRecord.store_id == _store_id(store_id),
            OrderRecord.source_order_id == source_order_id,
        )
        if eager:
            statement = statement.options(
                selectinload(OrderRecord.customer),
                selectinload(OrderRecord.items),
                selectinload(OrderRecord.documents),
            )
        return session.scalar(statement)

    @staticmethod
    def _ensure_source(session: Session, source: str) -> None:
        if session.get(SalesSourceRecord, source) is None:
            session.add(
                SalesSourceRecord(
                    key=source,
                    display_name=source.replace("-", " ").title(),
                )
            )

    @staticmethod
    def _find_or_create_customer(session: Session, customer: Customer) -> CustomerRecord:
        record = None
        if customer.email:
            record = session.scalar(
                select(CustomerRecord).where(CustomerRecord.email == customer.email.lower())
            )
        if record is None:
            record = CustomerRecord(
                name=customer.name,
                email=customer.email.lower() if customer.email else None,
                phone=customer.phone,
            )
            session.add(record)
        else:
            SqliteOrderRepository._update_customer(record, customer)
        return record

    @staticmethod
    def _update_customer(record: CustomerRecord, customer: Customer) -> None:
        record.name = customer.name
        record.email = customer.email.lower() if customer.email else None
        record.phone = customer.phone

    @staticmethod
    def _update_order(record: OrderRecord, order: SalesOrder) -> None:
        record.status = order.status.value
        record.placed_at = order.placed_at
        record.currency = order.currency
        record.subtotal = order.subtotal
        record.shipping_total = order.shipping_total
        record.discount_total = order.discount_total
        record.grand_total = order.grand_total
        record.notes = order.notes

    @staticmethod
    def _details_changed(record: OrderRecord, order: SalesOrder) -> bool:
        existing_items = [
            (
                item.external_id,
                item.sku,
                item.name,
                item.variant,
                item.quantity,
                item.unit_price,
                item.total,
            )
            for item in record.items
        ]
        incoming_items = [
            (
                item.external_id,
                item.sku,
                item.name,
                item.variant,
                item.quantity,
                item.unit_price,
                item.total,
            )
            for item in order.items
        ]
        existing_documents = [
            (
                document.document_type,
                document.external_id,
                document.file_name,
                document.download_url,
                document.file_path,
            )
            for document in record.documents
        ]
        incoming_documents = [
            (
                document.document_type.value,
                document.external_id,
                document.file_name,
                document.download_url,
                document.file_path,
            )
            for document in order.documents
        ]
        return (
            record.customer.name != order.customer.name
            or record.customer.email
            != (order.customer.email.lower() if order.customer.email else None)
            or record.customer.phone != order.customer.phone
            or record.currency != order.currency
            or record.subtotal != order.subtotal
            or record.shipping_total != order.shipping_total
            or record.discount_total != order.discount_total
            or record.grand_total != order.grand_total
            or record.notes != order.notes
            or existing_items != incoming_items
            or existing_documents != incoming_documents
        )

    @staticmethod
    def _escape_like(value: str) -> str:
        return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")

    @staticmethod
    def _item_record(item: OrderItem) -> OrderItemRecord:
        return OrderItemRecord(**item.model_dump())

    @staticmethod
    def _document_record(document: OrderDocument) -> OrderDocumentRecord:
        data = document.model_dump(mode="json")
        return OrderDocumentRecord(**data)

    @staticmethod
    def _to_domain(record: OrderRecord) -> SalesOrder:
        return SalesOrder(
            source=record.source_key,
            source_order_id=record.source_order_id,
            store_id=None if record.store_id == "default" else record.store_id,
            status=OrderStatus(record.status),
            placed_at=record.placed_at,
            customer=Customer(
                name=record.customer.name,
                email=record.customer.email,
                phone=record.customer.phone,
            ),
            items=[
                OrderItem(
                    external_id=item.external_id,
                    sku=item.sku,
                    name=item.name,
                    variant=item.variant,
                    quantity=item.quantity,
                    unit_price=item.unit_price,
                    total=item.total,
                )
                for item in record.items
            ],
            currency=record.currency,
            subtotal=record.subtotal,
            shipping_total=record.shipping_total,
            discount_total=record.discount_total,
            grand_total=record.grand_total,
            documents=[
                OrderDocument(
                    document_type=DocumentType(document.document_type),
                    external_id=document.external_id,
                    file_name=document.file_name,
                    download_url=document.download_url,
                    file_path=document.file_path,
                )
                for document in record.documents
            ],
            notes=record.notes,
        )

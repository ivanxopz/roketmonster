"""Repositorio SQLite para la bitácora de correos confirmados."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from roketmonster.modules.email_ingestion.application.ports import EmailIngestionRepository
from roketmonster.modules.email_ingestion.domain.models import EmailIngestion
from roketmonster.modules.email_ingestion.infrastructure.orm import EmailIngestionRecord
from roketmonster.modules.orders.application.services import OrderReference


class SqliteEmailIngestionRepository(EmailIngestionRepository):
    def __init__(self, session_factory: sessionmaker[Session]):
        self._session_factory = session_factory

    def exists(self, fingerprint: str) -> bool:
        with self._session_factory() as session:
            return (
                session.scalar(
                    select(EmailIngestionRecord.id).where(
                        EmailIngestionRecord.fingerprint == fingerprint
                    )
                )
                is not None
            )

    def create(self, ingestion: EmailIngestion) -> int:
        with self._session_factory.begin() as session:
            record = EmailIngestionRecord(
                fingerprint=ingestion.fingerprint,
                message_id=ingestion.message_id,
                subject=ingestion.subject,
                sender=ingestion.sender,
                source=ingestion.reference.source,
                source_order_id=ingestion.reference.source_order_id,
                store_id=ingestion.reference.store_id or "default",
                attachment_count=ingestion.attachment_count,
                created_at=ingestion.created_at,
            )
            session.add(record)
            session.flush()
            return record.id

    def list(self, *, limit: int = 100) -> list[EmailIngestion]:
        if limit < 1 or limit > 1000:
            raise ValueError("limit debe estar entre 1 y 1000.")
        with self._session_factory() as session:
            records = session.scalars(
                select(EmailIngestionRecord)
                .order_by(EmailIngestionRecord.created_at.desc())
                .limit(limit)
            )
            return [
                EmailIngestion(
                    id=record.id,
                    fingerprint=record.fingerprint,
                    message_id=record.message_id,
                    subject=record.subject,
                    sender=record.sender,
                    reference=OrderReference(
                        record.source,
                        record.source_order_id,
                        None if record.store_id == "default" else record.store_id,
                    ),
                    attachment_count=record.attachment_count,
                    created_at=record.created_at,
                )
                for record in records
            ]

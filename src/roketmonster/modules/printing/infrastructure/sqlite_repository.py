"""Persistencia SQLite para la auditoría de impresión."""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from roketmonster.modules.orders.application.services import OrderReference
from roketmonster.modules.printing.application.ports import PrintJobRepository
from roketmonster.modules.printing.domain.models import (
    DocumentKind,
    PrintJob,
    PrintJobStatus,
)
from roketmonster.modules.printing.infrastructure.orm import PrintJobRecord


class SqlitePrintJobRepository(PrintJobRepository):
    def __init__(self, session_factory: sessionmaker[Session]):
        self._session_factory = session_factory

    def create(self, job: PrintJob) -> int:
        with self._session_factory.begin() as session:
            record = PrintJobRecord(
                source=job.reference.source,
                source_order_id=job.reference.source_order_id,
                store_id=job.reference.store_id,
                document_kind=job.document_kind.value,
                status=job.status.value,
                file_path=job.file_path,
                printer_name=job.printer_name,
                copies=job.copies,
                error_message=job.error_message,
                created_at=job.created_at,
                updated_at=job.updated_at,
            )
            session.add(record)
            session.flush()
            return record.id

    def update(
        self,
        job_id: int,
        status: PrintJobStatus,
        *,
        printer_name: str | None = None,
        copies: int = 1,
        file_path: str | None = None,
        error_message: str | None = None,
    ) -> None:
        with self._session_factory.begin() as session:
            record = session.get(PrintJobRecord, job_id)
            if record is None:
                raise LookupError("El trabajo de impresión no existe.")
            record.status = status.value
            record.printer_name = printer_name or record.printer_name
            record.copies = copies
            record.file_path = file_path or record.file_path
            record.error_message = error_message
            record.updated_at = datetime.now(UTC)

    def list(self, *, limit: int = 100) -> list[PrintJob]:
        if limit < 1 or limit > 1000:
            raise ValueError("limit debe estar entre 1 y 1000.")
        with self._session_factory() as session:
            statement = (
                select(PrintJobRecord)
                .order_by(PrintJobRecord.created_at.desc(), PrintJobRecord.id.desc())
                .limit(limit)
            )
            return [self._to_domain(record) for record in session.scalars(statement)]

    @staticmethod
    def _to_domain(record: PrintJobRecord) -> PrintJob:
        return PrintJob(
            id=record.id,
            reference=OrderReference(
                source=record.source,
                source_order_id=record.source_order_id,
                store_id=record.store_id,
            ),
            document_kind=DocumentKind(record.document_kind),
            status=PrintJobStatus(record.status),
            file_path=record.file_path,
            printer_name=record.printer_name,
            copies=record.copies,
            error_message=record.error_message,
            created_at=record.created_at,
            updated_at=record.updated_at,
        )

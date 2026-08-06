"""Persistencia SQLite de la bitácora multicanal."""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from roketmonster.modules.sync_hub.application.ports import SyncRunRepository
from roketmonster.modules.sync_hub.domain.models import (
    ChannelSyncRun,
    SyncOperation,
    SyncRunStatus,
)
from roketmonster.modules.sync_hub.infrastructure.orm import ChannelSyncRunRecord


class SqliteSyncRunRepository(SyncRunRepository):
    def __init__(self, session_factory: sessionmaker[Session]):
        self._session_factory = session_factory

    def add(self, run: ChannelSyncRun) -> int:
        with self._session_factory.begin() as session:
            record = ChannelSyncRunRecord(
                channel_name=run.channel_name,
                operation=run.operation.value,
                status=run.status.value,
                orders_found=run.orders_found,
                new_count=run.new_count,
                existing_count=run.existing_count,
                issue_count=run.issue_count,
                message=run.message,
                occurred_at=run.occurred_at,
            )
            session.add(record)
            session.flush()
            return record.id

    def latest_by_channel(self) -> dict[str, ChannelSyncRun]:
        with self._session_factory() as session:
            latest_ids = select(func.max(ChannelSyncRunRecord.id)).group_by(
                ChannelSyncRunRecord.channel_name
            )
            statement = select(ChannelSyncRunRecord).where(
                ChannelSyncRunRecord.id.in_(latest_ids)
            )
            return {
                record.channel_name: self._to_domain(record)
                for record in session.scalars(statement)
            }

    @staticmethod
    def _to_domain(record: ChannelSyncRunRecord) -> ChannelSyncRun:
        return ChannelSyncRun(
            id=record.id,
            channel_name=record.channel_name,
            operation=SyncOperation(record.operation),
            status=SyncRunStatus(record.status),
            orders_found=record.orders_found,
            new_count=record.new_count,
            existing_count=record.existing_count,
            issue_count=record.issue_count,
            message=record.message,
            occurred_at=record.occurred_at,
        )

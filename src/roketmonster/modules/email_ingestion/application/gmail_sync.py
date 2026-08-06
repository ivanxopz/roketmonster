"""Coordinación entre Gmail y la importación universal existente."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from pathlib import Path

from roketmonster.modules.email_ingestion.application.ports import OAuthMailboxConnector
from roketmonster.modules.email_ingestion.application.services import EmailIngestionService
from roketmonster.modules.email_ingestion.domain.models import EmailPreview
from roketmonster.modules.orders.application.services import OrderReference


@dataclass(frozen=True)
class GmailCandidate:
    preview: EmailPreview
    raw_message: bytes = field(repr=False)


@dataclass(frozen=True)
class GmailSyncResult:
    candidates: tuple[GmailCandidate, ...]
    next_cursor: str | None
    skipped_duplicates: int


class GmailSyncService:
    def __init__(
        self,
        connector: OAuthMailboxConnector,
        ingestion: EmailIngestionService,
    ) -> None:
        self._connector = connector
        self._ingestion = ingestion

    def configure_client(self, path: Path) -> None:
        self._connector.configure_client(path)

    def is_connected(self) -> bool:
        return self._connector.is_connected()

    def account(self) -> str | None:
        account = getattr(self._connector, "account", None)
        return account() if account else None

    def connect(self) -> str:
        return self._connector.connect()

    def disconnect(self) -> None:
        self._connector.disconnect()

    def synchronize(self, *, cursor: str | None = None, limit: int = 20) -> GmailSyncResult:
        batch = self._connector.fetch_sales_messages(cursor=cursor, limit=limit)
        candidates: list[GmailCandidate] = []
        skipped = 0
        for raw in batch.messages:
            digest = hashlib.sha256(raw).hexdigest()
            preview = self._ingestion.preview_message(raw, source_name=f"gmail-{digest[:16]}.eml")
            if preview.already_imported:
                skipped += 1
                continue
            candidates.append(GmailCandidate(preview=preview, raw_message=raw))
        return GmailSyncResult(tuple(candidates), batch.next_cursor, skipped)

    def commit(
        self,
        candidate: GmailCandidate,
        *,
        target_reference: OrderReference | None = None,
        confirmed: bool = False,
    ) -> OrderReference:
        return self._ingestion.commit(
            candidate.preview,
            target_reference=target_reference,
            raw_message=candidate.raw_message,
            confirmed=confirmed,
        )

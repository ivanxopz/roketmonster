"""Especialización Gmail del coordinador común de buzones."""

from __future__ import annotations

from roketmonster.modules.email_ingestion.application.mailbox_sync import (
    MailboxCandidate,
    MailboxSyncResult,
    MailboxSyncService,
)
from roketmonster.modules.email_ingestion.application.ports import OAuthMailboxConnector
from roketmonster.modules.email_ingestion.application.services import EmailIngestionService

GmailCandidate = MailboxCandidate
GmailSyncResult = MailboxSyncResult


class GmailSyncService(MailboxSyncService):
    def __init__(
        self,
        connector: OAuthMailboxConnector,
        ingestion: EmailIngestionService,
    ) -> None:
        super().__init__("gmail", connector, ingestion)

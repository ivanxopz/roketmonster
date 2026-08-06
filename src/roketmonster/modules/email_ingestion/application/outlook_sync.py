"""Especialización Outlook del coordinador común de buzones."""

from __future__ import annotations

from roketmonster.modules.email_ingestion.application.mailbox_sync import MailboxSyncService
from roketmonster.modules.email_ingestion.application.services import EmailIngestionService
from roketmonster.modules.email_ingestion.infrastructure.outlook_connector import OutlookConnector


class OutlookSyncService(MailboxSyncService):
    def __init__(self, connector: OutlookConnector, ingestion: EmailIngestionService):
        super().__init__("outlook", connector, ingestion)
        self._outlook_connector = connector

    def configure_application(self, client_id: str, tenant_id: str = "common") -> None:
        self._outlook_connector.configure_application(client_id, tenant_id)

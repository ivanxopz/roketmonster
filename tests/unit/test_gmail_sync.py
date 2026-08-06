import base64
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from roketmonster.infrastructure.database import create_database_engine, create_session_factory
from roketmonster.modules.email_ingestion.application.gmail_sync import GmailSyncService
from roketmonster.modules.email_ingestion.application.ports import (
    MailboxBatch,
    OAuthMailboxConnector,
)
from roketmonster.modules.email_ingestion.application.services import EmailIngestionService
from roketmonster.modules.email_ingestion.infrastructure.credential_store import CredentialStore
from roketmonster.modules.email_ingestion.infrastructure.document_storage import (
    LocalDocumentStorage,
)
from roketmonster.modules.email_ingestion.infrastructure.eml_reader import EmlReader
from roketmonster.modules.email_ingestion.infrastructure.gmail_connector import (
    DEFAULT_QUERY,
    GmailConnectionError,
    GmailConnector,
)
from roketmonster.modules.email_ingestion.infrastructure.orm import (
    EmailIngestionRecord,  # noqa: F401
)
from roketmonster.modules.email_ingestion.infrastructure.sqlite_repository import (
    SqliteEmailIngestionRepository,
)
from roketmonster.modules.orders.application.services import OrderManagementService
from roketmonster.modules.orders.infrastructure.orm import Base
from roketmonster.modules.orders.infrastructure.sqlite_repository import SqliteOrderRepository
from tests.integration.test_email_ingestion import write_email


class MemoryCredentialStore(CredentialStore):
    def __init__(self):
        self.values: dict[str, str] = {}

    def get(self, key: str) -> str | None:
        return self.values.get(key)

    def set(self, key: str, value: str) -> None:
        self.values[key] = value

    def delete(self, key: str) -> None:
        self.values.pop(key, None)


class FakeMailboxConnector(OAuthMailboxConnector):
    def __init__(self, messages: tuple[bytes, ...]):
        self.messages = messages
        self.connected = False

    def configure_client(self, client_secrets_path: Path) -> None:
        del client_secrets_path

    def is_connected(self) -> bool:
        return self.connected

    def connect(self) -> str:
        self.connected = True
        return "ventas@example.com"

    def disconnect(self) -> None:
        self.connected = False

    def fetch_sales_messages(
        self, *, cursor: str | None = None, limit: int = 100
    ) -> MailboxBatch:
        del cursor, limit
        return MailboxBatch(self.messages, "next-page")


class _Executable:
    def __init__(self, value):
        self.value = value

    def execute(self):
        return self.value


class _MessagesApi:
    def __init__(self, raw: bytes):
        self.raw = raw
        self.list_arguments = None

    def list(self, **kwargs):
        self.list_arguments = kwargs
        return _Executable({"messages": [{"id": "M1"}], "nextPageToken": "P2"})

    def get(self, **kwargs):
        del kwargs
        encoded = base64.urlsafe_b64encode(self.raw).decode("ascii").rstrip("=")
        return _Executable({"raw": encoded})


class _UsersApi:
    def __init__(self, messages: _MessagesApi):
        self._messages = messages

    def messages(self):
        return self._messages


class _GmailApi:
    def __init__(self, raw: bytes):
        self.messages_api = _MessagesApi(raw)

    def users(self):
        return _UsersApi(self.messages_api)


class GmailSyncTests(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary_directory.name)
        message_path = self.root / "source.eml"
        write_email(message_path, order_id="GMAIL-1")
        self.raw = message_path.read_bytes()
        message_path.unlink()
        self.engine = create_database_engine("sqlite:///:memory:")
        Base.metadata.create_all(self.engine)
        factory = create_session_factory(self.engine)
        repository = SqliteOrderRepository(factory)
        ingestion = EmailIngestionService(
            reader=EmlReader(),
            ingestions=SqliteEmailIngestionRepository(factory),
            documents=LocalDocumentStorage(self.root / "documents"),
            orders=OrderManagementService(repository),
            order_repository=repository,
        )
        self.sync = GmailSyncService(FakeMailboxConnector((self.raw,)), ingestion)
        self.repository = repository

    def tearDown(self):
        self.engine.dispose()
        self.temporary_directory.cleanup()

    def test_remote_message_stays_in_memory_and_duplicates_are_skipped(self):
        result = self.sync.synchronize(limit=20)

        self.assertEqual(len(result.candidates), 1)
        self.assertEqual(result.next_cursor, "next-page")
        self.assertEqual(list(self.root.glob("*.eml")), [])
        self.sync.commit(result.candidates[0], confirmed=True)

        repeated = self.sync.synchronize(limit=20)
        self.assertEqual(repeated.candidates, ())
        self.assertEqual(repeated.skipped_duplicates, 1)
        self.assertEqual(self.repository.list()[0].source_order_id, "GMAIL-1")

    def test_gmail_client_json_is_validated_before_oauth(self):
        connector = GmailConnector(MemoryCredentialStore())
        invalid = self.root / "invalid.json"
        invalid.write_text("{}", encoding="utf-8")
        valid = self.root / "valid.json"
        valid.write_text(
            json.dumps({"installed": {"client_id": "id", "client_secret": "secret"}}),
            encoding="utf-8",
        )

        with self.assertRaises(GmailConnectionError):
            connector.configure_client(invalid)
        connector.configure_client(valid)

    def test_gmail_fetch_uses_readonly_query_and_decodes_raw_message(self):
        connector = GmailConnector(MemoryCredentialStore())
        api = _GmailApi(self.raw)
        with patch.object(connector, "_load_credentials", return_value=object()), patch.object(
            connector, "_service", return_value=api
        ):
            result = connector.fetch_sales_messages(cursor="P1", limit=20)

        self.assertEqual(result.messages, (self.raw,))
        self.assertEqual(result.next_cursor, "P2")
        self.assertEqual(api.messages_api.list_arguments["q"], DEFAULT_QUERY)
        self.assertEqual(api.messages_api.list_arguments["pageToken"], "P1")


if __name__ == "__main__":
    unittest.main()

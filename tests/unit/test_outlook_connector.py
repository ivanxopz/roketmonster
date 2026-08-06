import unittest
from unittest.mock import Mock, patch

from roketmonster.modules.email_ingestion.infrastructure.outlook_connector import (
    CLIENT_ID_KEY,
    MAIL_READ_SCOPE,
    TENANT_KEY,
    OutlookConnectionError,
    OutlookConnector,
)
from tests.unit.test_gmail_sync import MemoryCredentialStore


class OutlookConnectorTests(unittest.TestCase):
    def setUp(self):
        self.store = MemoryCredentialStore()
        self.connector = OutlookConnector(self.store)

    def test_validates_and_persists_public_application_identity(self):
        with self.assertRaises(OutlookConnectionError):
            self.connector.configure_application("not-a-guid")

        self.connector.configure_application(
            "12345678-1234-1234-1234-123456789012",
            "common",
        )

        self.assertEqual(
            self.store.get(CLIENT_ID_KEY),
            "12345678-1234-1234-1234-123456789012",
        )
        self.assertEqual(self.store.get(TENANT_KEY), "common")

    def test_rejects_external_pagination_url_before_request(self):
        with patch.object(self.connector, "_access_token", return_value="TOKEN"), patch(
            "roketmonster.modules.email_ingestion.infrastructure.outlook_connector.requests.get"
        ) as request, self.assertRaises(OutlookConnectionError):
            self.connector.fetch_sales_messages(
                cursor="https://attacker.example/messages",
                limit=20,
            )

        request.assert_not_called()

    def test_fetches_graph_page_and_mime_with_mail_read_token(self):
        page = Mock()
        page.json.return_value = {
            "value": [{"id": "MESSAGE/1"}],
            "@odata.nextLink": (
                "https://graph.microsoft.com/v1.0/me/mailFolders/inbox/messages?$skip=20"
            ),
        }
        page.raise_for_status.return_value = None
        mime = Mock()
        mime.headers = {"Content-Length": "12"}
        mime.iter_content.return_value = [b"Subject: X\n", b"\nBody"]
        mime.raise_for_status.return_value = None

        with patch.object(self.connector, "_access_token", return_value="TOKEN"), patch(
            "roketmonster.modules.email_ingestion.infrastructure.outlook_connector.requests.get",
            side_effect=[page, mime],
        ) as request:
            result = self.connector.fetch_sales_messages(limit=20)

        self.assertEqual(result.messages, (b"Subject: X\n\nBody",))
        self.assertIn("$skip=20", result.next_cursor)
        self.assertEqual(
            request.call_args_list[0].kwargs["headers"]["Authorization"],
            "Bearer TOKEN",
        )
        self.assertIn("MESSAGE%2F1", request.call_args_list[1].args[0])
        self.assertEqual(MAIL_READ_SCOPE, "Mail.Read")


if __name__ == "__main__":
    unittest.main()

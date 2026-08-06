"""Adaptador Gmail API con OAuth de escritorio y permiso de solo lectura."""

from __future__ import annotations

import base64
import json
from pathlib import Path
from typing import Any
from urllib.parse import urlencode
from urllib.request import Request as UrlRequest
from urllib.request import urlopen

from roketmonster.modules.email_ingestion.application.ports import (
    MailboxBatch,
    OAuthMailboxConnector,
)
from roketmonster.modules.email_ingestion.infrastructure.credential_store import (
    CredentialStore,
)

GMAIL_READONLY_SCOPE = "https://www.googleapis.com/auth/gmail.readonly"
DEFAULT_QUERY = "newer_than:30d {pedido orden compra venta boleta factura}"
TOKEN_KEY = "gmail-oauth-token"
ACCOUNT_KEY = "gmail-account"
MAX_CLIENT_FILE_BYTES = 64 * 1024


class GmailConnectionError(RuntimeError):
    """La conexión Gmail no pudo configurarse o utilizarse de forma segura."""


class GmailConnector(OAuthMailboxConnector):
    def __init__(self, credentials: CredentialStore):
        self._credentials_store = credentials
        self._client_secrets_path: Path | None = None

    def configure_client(self, client_secrets_path: Path) -> None:
        path = client_secrets_path.resolve()
        if path.suffix.lower() != ".json" or not path.is_file():
            raise GmailConnectionError(
                "Seleccione el JSON OAuth para una aplicación de escritorio."
            )
        if not 1 <= path.stat().st_size <= MAX_CLIENT_FILE_BYTES:
            raise GmailConnectionError("El archivo OAuth está vacío o supera 64 KB.")
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
            installed = payload["installed"]
            if not installed.get("client_id") or not installed.get("client_secret"):
                raise KeyError
        except (json.JSONDecodeError, KeyError, TypeError) as error:
            raise GmailConnectionError(
                "El JSON no corresponde a credenciales OAuth de tipo Escritorio."
            ) from error
        self._client_secrets_path = path

    def is_connected(self) -> bool:
        return self._credentials_store.get(TOKEN_KEY) is not None

    def account(self) -> str | None:
        return self._credentials_store.get(ACCOUNT_KEY)

    def connect(self) -> str:
        if self._client_secrets_path is None:
            raise GmailConnectionError("Primero seleccione el JSON OAuth de Google Cloud.")
        try:
            from google_auth_oauthlib.flow import InstalledAppFlow  # type: ignore[import-untyped]

            flow = InstalledAppFlow.from_client_secrets_file(
                str(self._client_secrets_path), [GMAIL_READONLY_SCOPE]
            )
            credentials = flow.run_local_server(
                host="127.0.0.1",
                port=0,
                open_browser=True,
                authorization_prompt_message="Autorice ROKETMONSTER en su navegador.",
                success_message="Autorización completada. Puede volver a ROKETMONSTER.",
            )
            service = self._service(credentials)
            profile = service.users().getProfile(userId="me").execute()
            account = str(profile.get("emailAddress") or "Cuenta Gmail")[:320]
            self._credentials_store.set(TOKEN_KEY, credentials.to_json())
            self._credentials_store.set(ACCOUNT_KEY, account)
            return account
        except GmailConnectionError:
            raise
        except Exception as error:
            raise GmailConnectionError(
                "Google no completó la autorización. Revise la configuración OAuth."
            ) from error

    def disconnect(self) -> None:
        serialized = self._credentials_store.get(TOKEN_KEY)
        try:
            if serialized:
                token_data = json.loads(serialized)
                token = token_data.get("refresh_token") or token_data.get("token")
                if token:
                    request = UrlRequest(
                        "https://oauth2.googleapis.com/revoke",
                        data=urlencode({"token": token}).encode("ascii"),
                        headers={"Content-Type": "application/x-www-form-urlencoded"},
                        method="POST",
                    )
                    with urlopen(request, timeout=10):  # noqa: S310
                        pass
        except Exception:
            pass
        finally:
            self._credentials_store.delete(TOKEN_KEY)
            self._credentials_store.delete(ACCOUNT_KEY)

    def fetch_sales_messages(
        self,
        *,
        cursor: str | None = None,
        limit: int = 100,
    ) -> MailboxBatch:
        if not 1 <= limit <= 100:
            raise ValueError("limit debe estar entre 1 y 100.")
        try:
            service = self._service(self._load_credentials())
            request = service.users().messages().list(
                userId="me",
                q=DEFAULT_QUERY,
                maxResults=limit,
                pageToken=cursor,
                includeSpamTrash=False,
            )
            response = request.execute()
            messages: list[bytes] = []
            for candidate in response.get("messages", []):
                result = (
                    service.users()
                    .messages()
                    .get(userId="me", id=candidate["id"], format="raw")
                    .execute()
                )
                encoded = str(result.get("raw") or "")
                if encoded:
                    messages.append(base64.urlsafe_b64decode(encoded + "=" * (-len(encoded) % 4)))
            return MailboxBatch(
                messages=tuple(messages),
                next_cursor=response.get("nextPageToken"),
            )
        except GmailConnectionError:
            raise
        except Exception as error:
            raise GmailConnectionError(
                "No fue posible leer Gmail. Intente reconectar la cuenta."
            ) from error

    def _load_credentials(self) -> Any:
        serialized = self._credentials_store.get(TOKEN_KEY)
        if not serialized:
            raise GmailConnectionError("Gmail no está conectado.")
        try:
            from google.auth.transport.requests import Request
            from google.oauth2.credentials import Credentials

            credentials = Credentials.from_authorized_user_info(
                json.loads(serialized), [GMAIL_READONLY_SCOPE]
            )
            if credentials.expired and credentials.refresh_token:
                credentials.refresh(Request())
                self._credentials_store.set(TOKEN_KEY, credentials.to_json())
            if not credentials.valid:
                raise GmailConnectionError("La autorización Gmail ya no es válida.")
            return credentials
        except GmailConnectionError:
            raise
        except Exception as error:
            raise GmailConnectionError("El token Gmail almacenado no es válido.") from error

    @staticmethod
    def _service(credentials: Any) -> Any:
        from googleapiclient.discovery import build  # type: ignore[import-untyped]

        return build("gmail", "v1", credentials=credentials, cache_discovery=False)

"""Adaptador Microsoft Graph para Outlook con OAuth delegado de solo lectura."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any
from urllib.parse import quote, urlparse
from uuid import UUID

import requests

from roketmonster.modules.email_ingestion.application.ports import (
    MailboxBatch,
    OAuthMailboxConnector,
)
from roketmonster.modules.email_ingestion.infrastructure.credential_store import (
    CredentialStore,
)
from roketmonster.modules.email_ingestion.infrastructure.eml_reader import MAX_EMAIL_BYTES

GRAPH_ROOT = "https://graph.microsoft.com/v1.0"
MAIL_READ_SCOPE = "Mail.Read"
CACHE_KEY = "outlook-msal-cache"
ACCOUNT_KEY = "outlook-account"
CLIENT_ID_KEY = "outlook-client-id"
TENANT_KEY = "outlook-tenant"
ALLOWED_TENANTS = {"common", "organizations", "consumers"}


class OutlookConnectionError(RuntimeError):
    """La configuración o lectura de Outlook no pudo completarse."""


class OutlookConnector(OAuthMailboxConnector):
    def __init__(self, credentials: CredentialStore):
        self._credentials_store = credentials

    def configure_application(self, client_id: str, tenant_id: str = "common") -> None:
        client = client_id.strip()
        tenant = tenant_id.strip().lower() or "common"
        try:
            UUID(client)
            if tenant not in ALLOWED_TENANTS:
                UUID(tenant)
        except ValueError as error:
            raise OutlookConnectionError(
                "Client ID o Tenant ID de Microsoft no es válido."
            ) from error
        self._credentials_store.set(CLIENT_ID_KEY, client)
        self._credentials_store.set(TENANT_KEY, tenant)

    def configure_client(self, client_secrets_path: Path) -> None:
        path = client_secrets_path.resolve()
        if path.suffix.lower() != ".json" or not path.is_file() or path.stat().st_size > 64 * 1024:
            raise OutlookConnectionError("Seleccione una configuración Outlook JSON válida.")
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
            self.configure_application(payload["client_id"], payload.get("tenant_id", "common"))
        except (json.JSONDecodeError, KeyError, TypeError) as error:
            raise OutlookConnectionError("El JSON Outlook no contiene client_id.") from error

    def is_connected(self) -> bool:
        return self._credentials_store.get(CACHE_KEY) is not None

    def account(self) -> str | None:
        return self._credentials_store.get(ACCOUNT_KEY)

    def connect(self) -> str:
        application, cache = self._application()
        try:
            result = application.acquire_token_interactive(
                scopes=[MAIL_READ_SCOPE],
                redirect_uri="http://localhost",
                prompt="select_account",
            )
        except Exception as error:
            raise OutlookConnectionError(
                "Microsoft no completó la autorización. Revise el registro de la aplicación."
            ) from error
        if "access_token" not in result:
            description = str(result.get("error_description") or "Autorización cancelada.")
            raise OutlookConnectionError(description[:500])
        self._save_cache(cache)
        claims = result.get("id_token_claims") or {}
        account = str(claims.get("preferred_username") or claims.get("email") or "Outlook")[:320]
        self._credentials_store.set(ACCOUNT_KEY, account)
        return account

    def disconnect(self) -> None:
        try:
            application, cache = self._application()
            for account in application.get_accounts():
                application.remove_account(account)
            self._save_cache(cache)
        except OutlookConnectionError:
            pass
        finally:
            self._credentials_store.delete(CACHE_KEY)
            self._credentials_store.delete(ACCOUNT_KEY)

    def fetch_sales_messages(
        self,
        *,
        cursor: str | None = None,
        limit: int = 100,
    ) -> MailboxBatch:
        if not 1 <= limit <= 100:
            raise ValueError("limit debe estar entre 1 y 100.")
        token = self._access_token()
        url = cursor or (
            f"{GRAPH_ROOT}/me/mailFolders/inbox/messages"
            f"?$top={limit}&$select=id&$orderby=receivedDateTime%20desc"
        )
        self._validate_graph_url(url)
        headers = {"Authorization": f"Bearer {token}", "Accept": "application/json"}
        try:
            response = requests.get(url, headers=headers, timeout=20)
            response.raise_for_status()
            payload = response.json()
            messages = tuple(
                self._download_mime(str(item["id"]), headers)
                for item in payload.get("value", [])
                if item.get("id")
            )
            next_cursor = payload.get("@odata.nextLink")
            if next_cursor:
                self._validate_graph_url(next_cursor)
            return MailboxBatch(messages=messages, next_cursor=next_cursor)
        except OutlookConnectionError:
            raise
        except Exception as error:
            raise OutlookConnectionError(
                "No fue posible leer Outlook. Intente reconectar la cuenta."
            ) from error

    def _download_mime(self, message_id: str, headers: dict[str, str]) -> bytes:
        if not 1 <= len(message_id) <= 500:
            raise OutlookConnectionError("Microsoft devolvió un identificador no válido.")
        url = f"{GRAPH_ROOT}/me/messages/{quote(message_id, safe='')}/$value"
        response = requests.get(url, headers=headers, timeout=20, stream=True)
        response.raise_for_status()
        declared = int(response.headers.get("Content-Length") or 0)
        if declared > MAX_EMAIL_BYTES:
            raise OutlookConnectionError("Un correo Outlook supera el límite de 25 MB.")
        content = bytearray()
        for chunk in response.iter_content(chunk_size=64 * 1024):
            content.extend(chunk)
            if len(content) > MAX_EMAIL_BYTES:
                raise OutlookConnectionError("Un correo Outlook supera el límite de 25 MB.")
        return bytes(content)

    def _access_token(self) -> str:
        application, cache = self._application()
        accounts = application.get_accounts()
        if not accounts:
            raise OutlookConnectionError("Outlook no está conectado.")
        result = application.acquire_token_silent([MAIL_READ_SCOPE], account=accounts[0])
        self._save_cache(cache)
        if not result or "access_token" not in result:
            raise OutlookConnectionError("La autorización Outlook expiró; vuelva a conectar.")
        return str(result["access_token"])

    def _application(self) -> tuple[Any, Any]:
        import msal  # type: ignore[import-untyped]

        client_id = self._credentials_store.get(CLIENT_ID_KEY)
        tenant = self._credentials_store.get(TENANT_KEY) or "common"
        if not client_id:
            raise OutlookConnectionError("Primero configure el Client ID de Microsoft.")
        cache = msal.SerializableTokenCache()
        serialized = self._credentials_store.get(CACHE_KEY)
        if serialized:
            cache.deserialize(serialized)
        application = msal.PublicClientApplication(
            client_id,
            authority=f"https://login.microsoftonline.com/{tenant}",
            token_cache=cache,
        )
        return application, cache

    def _save_cache(self, cache: Any) -> None:
        if cache.has_state_changed:
            self._credentials_store.set(CACHE_KEY, cache.serialize())

    @staticmethod
    def _validate_graph_url(url: str) -> None:
        parsed = urlparse(url)
        if (
            parsed.scheme != "https"
            or parsed.hostname != "graph.microsoft.com"
            or not parsed.path.startswith("/v1.0/")
        ):
            raise OutlookConnectionError("Microsoft devolvió un enlace de paginación no seguro.")

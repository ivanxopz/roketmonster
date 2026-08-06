"""Contratos para archivos EML, almacenamiento e integraciones OAuth futuras."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from roketmonster.modules.email_ingestion.domain.models import EmailIngestion
from roketmonster.modules.orders.application.services import OrderReference
from roketmonster.modules.orders.domain.models import DocumentType


@dataclass(frozen=True)
class ParsedAttachment:
    file_name: str
    content_type: str
    content: bytes


@dataclass(frozen=True)
class ParsedEmail:
    fingerprint: str
    message_id: str | None
    subject: str
    sender: str
    received_at: datetime
    body_text: str
    attachments: tuple[ParsedAttachment, ...]


@dataclass(frozen=True)
class StoredDocument:
    path: Path
    created: bool


class EmailReader(ABC):
    @abstractmethod
    def read(self, path: Path) -> ParsedEmail:
        """Analiza un archivo local sin ejecutar contenido activo."""

    @abstractmethod
    def read_bytes(self, raw: bytes, *, source_name: str) -> ParsedEmail:
        """Analiza un mensaje recibido en memoria sin persistir el EML."""


class DocumentStorage(ABC):
    @abstractmethod
    def store(
        self,
        reference: OrderReference,
        attachment: ParsedAttachment,
        digest: str,
        document_type: DocumentType,
    ) -> StoredDocument:
        """Guarda un documento validado dentro del almacenamiento administrado."""


class EmailIngestionRepository(ABC):
    @abstractmethod
    def exists(self, fingerprint: str) -> bool:
        """Indica si el correo ya fue confirmado anteriormente."""

    @abstractmethod
    def create(self, ingestion: EmailIngestion) -> int:
        """Registra una importación confirmada."""

    @abstractmethod
    def list(self, *, limit: int = 100) -> list[EmailIngestion]:
        """Lista importaciones recientes."""


@dataclass(frozen=True)
class MailboxBatch:
    messages: tuple[bytes, ...]
    next_cursor: str | None


class OAuthMailboxConnector(ABC):
    """Puerto común para futuros adaptadores Gmail y Outlook."""

    @abstractmethod
    def configure_client(self, client_secrets_path: Path) -> None:
        """Configura credenciales OAuth locales, nunca incluidas en Git."""

    @abstractmethod
    def is_connected(self) -> bool:
        """Indica si existe una autorización reutilizable."""

    @abstractmethod
    def connect(self) -> str:
        """Autoriza en el navegador del sistema y devuelve la cuenta."""

    @abstractmethod
    def disconnect(self) -> None:
        """Revoca localmente el acceso y elimina el token administrado."""

    @abstractmethod
    def fetch_sales_messages(
        self,
        *,
        cursor: str | None = None,
        limit: int = 100,
    ) -> MailboxBatch:
        """Descarga mensajes candidatos de manera incremental."""

"""Lector defensivo de mensajes EML locales."""

from __future__ import annotations

import hashlib
from datetime import UTC, datetime
from email import policy
from email.parser import BytesParser
from email.utils import parseaddr, parsedate_to_datetime
from html.parser import HTMLParser
from pathlib import Path

from roketmonster.modules.email_ingestion.application.ports import (
    EmailReader,
    ParsedAttachment,
    ParsedEmail,
)

MAX_EMAIL_BYTES = 25 * 1024 * 1024
MAX_ATTACHMENT_BYTES = 10 * 1024 * 1024
MAX_ATTACHMENTS = 20
MAX_BODY_CHARACTERS = 200_000


class EmailFileError(ValueError):
    """El archivo no cumple las reglas de seguridad o formato."""


class _TextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []

    def handle_data(self, data: str) -> None:
        self.parts.append(data)

    def handle_starttag(self, tag: str, attrs) -> None:  # noqa: ANN001, ARG002
        if tag in {"br", "p", "div", "li", "tr"}:
            self.parts.append("\n")

    def text(self) -> str:
        return "\n".join(line.strip() for line in "".join(self.parts).splitlines() if line.strip())


class EmlReader(EmailReader):
    def read(self, path: Path) -> ParsedEmail:
        source = path.resolve()
        if source.suffix.lower() != ".eml" or not source.is_file():
            raise EmailFileError("Seleccione un archivo local con extensión .eml.")
        size = source.stat().st_size
        if size < 1 or size > MAX_EMAIL_BYTES:
            raise EmailFileError("El correo debe pesar entre 1 byte y 25 MB.")

        return self._parse(source.read_bytes(), fallback_timestamp=source.stat().st_mtime)

    def read_bytes(self, raw: bytes, *, source_name: str) -> ParsedEmail:
        if not source_name.lower().endswith(".eml"):
            raise EmailFileError("El mensaje remoto no tiene formato EML.")
        if not 1 <= len(raw) <= MAX_EMAIL_BYTES:
            raise EmailFileError("El correo debe pesar entre 1 byte y 25 MB.")
        return self._parse(raw, fallback_timestamp=datetime.now(UTC).timestamp())

    @staticmethod
    def _parse(raw: bytes, *, fallback_timestamp: float) -> ParsedEmail:
        try:
            message = BytesParser(policy=policy.default).parsebytes(raw)
        except Exception as error:
            raise EmailFileError("El archivo EML está dañado o no es legible.") from error

        attachments: list[ParsedAttachment] = []
        plain_parts: list[str] = []
        html_parts: list[str] = []
        for part in message.walk():
            if part.is_multipart():
                continue
            disposition = part.get_content_disposition()
            file_name = Path(part.get_filename() or "").name.strip()
            if disposition == "attachment" or file_name:
                if len(attachments) >= MAX_ATTACHMENTS:
                    raise EmailFileError("El correo supera el máximo de 20 adjuntos.")
                decoded = part.get_payload(decode=True)
                attachment_content = decoded if isinstance(decoded, bytes) else b""
                if len(attachment_content) > MAX_ATTACHMENT_BYTES:
                    raise EmailFileError(f"El adjunto {file_name or 'sin nombre'} supera 10 MB.")
                attachments.append(
                    ParsedAttachment(
                        file_name=file_name or f"adjunto-{len(attachments) + 1}",
                        content_type=part.get_content_type(),
                        content=attachment_content,
                    )
                )
                continue
            if part.get_content_type() not in {"text/plain", "text/html"}:
                continue
            try:
                body_content = part.get_content()
            except (LookupError, UnicodeError):
                decoded = part.get_payload(decode=True)
                body_content = (
                    decoded.decode("utf-8", errors="replace")
                    if isinstance(decoded, bytes)
                    else ""
                )
            if part.get_content_type() == "text/plain":
                plain_parts.append(str(body_content))
            else:
                html_parts.append(str(body_content))

        body = "\n".join(plain_parts).strip()
        if not body and html_parts:
            extractor = _TextExtractor()
            extractor.feed("\n".join(html_parts))
            body = extractor.text()
        body = body[:MAX_BODY_CHARACTERS]

        fallback = datetime.fromtimestamp(fallback_timestamp, tz=UTC)
        try:
            received_at = parsedate_to_datetime(message.get("Date", "")) or fallback
            if received_at.tzinfo is None:
                received_at = received_at.replace(tzinfo=UTC)
            received_at = received_at.astimezone(UTC)
        except (TypeError, ValueError, OverflowError):
            received_at = fallback

        return ParsedEmail(
            fingerprint=hashlib.sha256(raw).hexdigest(),
            message_id=str(message.get("Message-ID") or "").strip() or None,
            subject=str(message.get("Subject") or "(sin asunto)")[:1000],
            sender=parseaddr(str(message.get("From") or ""))[1][:500],
            received_at=received_at,
            body_text=body,
            attachments=tuple(attachments),
        )

"""Almacenamiento administrado y resistente a traversal."""

from __future__ import annotations

import os
import re
from pathlib import Path

from roketmonster.modules.email_ingestion.application.ports import (
    DocumentStorage,
    ParsedAttachment,
    StoredDocument,
)
from roketmonster.modules.orders.application.services import OrderReference
from roketmonster.modules.orders.domain.models import DocumentType


def _safe_component(value: str, fallback: str) -> str:
    normalized = re.sub(r"[^A-Za-z0-9._-]+", "-", value).strip(".-")
    return (normalized[:120] or fallback).lower()


class LocalDocumentStorage(DocumentStorage):
    def __init__(self, root: Path):
        self._root = root.resolve()

    def store(
        self,
        reference: OrderReference,
        attachment: ParsedAttachment,
        digest: str,
        document_type: DocumentType,
    ) -> StoredDocument:
        del document_type
        directory = (
            self._root
            / _safe_component(reference.source, "origen")
            / _safe_component(reference.source_order_id, "pedido")
        ).resolve()
        if not directory.is_relative_to(self._root):
            raise ValueError("La ruta del documento no es segura.")
        directory.mkdir(parents=True, exist_ok=True)
        name = _safe_component(Path(attachment.file_name).name, "documento.pdf")
        if not name.endswith(".pdf"):
            name += ".pdf"
        target = (directory / f"{digest[:12]}-{name}").resolve()
        if not target.is_relative_to(self._root):
            raise ValueError("La ruta del documento no es segura.")
        if target.exists():
            return StoredDocument(path=target, created=False)
        temporary = target.with_suffix(target.suffix + ".tmp")
        try:
            temporary.write_bytes(attachment.content)
            os.replace(temporary, target)
        finally:
            temporary.unlink(missing_ok=True)
        return StoredDocument(path=target, created=True)

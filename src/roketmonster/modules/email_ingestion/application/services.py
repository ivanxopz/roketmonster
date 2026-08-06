"""Casos de uso para previsualizar y confirmar correos de venta."""

from __future__ import annotations

import hashlib
import re
from datetime import UTC, datetime
from decimal import Decimal
from io import BytesIO
from pathlib import Path

from pypdf import PdfReader

from roketmonster.modules.email_ingestion.application.ports import (
    DocumentStorage,
    EmailIngestionRepository,
    EmailReader,
    ParsedAttachment,
    ParsedEmail,
)
from roketmonster.modules.email_ingestion.domain.models import (
    EmailAttachmentPreview,
    EmailIngestion,
    EmailPreview,
)
from roketmonster.modules.orders.application.repositories import OrderRepository
from roketmonster.modules.orders.application.services import (
    OrderManagementService,
    OrderReference,
)
from roketmonster.modules.orders.domain.models import (
    Customer,
    DocumentType,
    OrderDocument,
    OrderItem,
    OrderStatus,
    SalesOrder,
)


class EmailConfirmationRequired(RuntimeError):
    """La importación requiere confirmación humana."""


class DuplicateEmailError(ValueError):
    """La huella del correo ya fue registrada."""


class InvalidEmailImport(ValueError):
    """La vista previa no contiene datos suficientes o seguros."""


_ORDER_PATTERN = re.compile(
    r"\b(?:pedido|orden|order|compra)\s*(?:n(?:ro|um|[.°º])?\s*)?"
    r"[:#-]?\s*([A-Z0-9][A-Z0-9._-]*\d[A-Z0-9._-]*|\d+)\b",
    re.IGNORECASE,
)
_EMAIL_PATTERN = re.compile(r"\b[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}\b")
_PHONE_PATTERN = re.compile(r"(?<!\d)(\+?\d[\d ()-]{7,}\d)(?!\d)")
_CUSTOMER_PATTERN = re.compile(
    r"^(?:cliente|comprador|nombre)\s*:\s*(.+)$", re.IGNORECASE | re.MULTILINE
)
_ITEM_PREFIX_PATTERN = re.compile(r"^\s*(\d{1,4})\s*[x×]\s*(.+?)\s*$", re.IGNORECASE)
_ITEM_SUFFIX_PATTERN = re.compile(r"^\s*(.+?)\s*[x×]\s*(\d{1,4})\s*$", re.IGNORECASE)
_PRODUCT_PATTERN = re.compile(r"^\s*(?:producto|art[ií]culo)\s*:\s*(.+?)\s*$", re.IGNORECASE)
_QUANTITY_PATTERN = re.compile(r"^\s*cantidad\s*:\s*(\d{1,4})\s*$", re.IGNORECASE)


class EmailIngestionService:
    def __init__(
        self,
        *,
        reader: EmailReader,
        ingestions: EmailIngestionRepository,
        documents: DocumentStorage,
        orders: OrderManagementService,
        order_repository: OrderRepository,
    ) -> None:
        self._reader = reader
        self._ingestions = ingestions
        self._documents = documents
        self._orders = orders
        self._order_repository = order_repository

    def preview(self, path: Path) -> EmailPreview:
        parsed = self._reader.read(path)
        return self._build_preview(parsed, path.resolve())

    def preview_message(self, raw: bytes, *, source_name: str) -> EmailPreview:
        """Previsualiza un correo remoto manteniendo su contenido solo en memoria."""
        parsed = self._reader.read_bytes(raw, source_name=source_name)
        return self._build_preview(parsed, Path(source_name))

    def _build_preview(self, parsed: ParsedEmail, source_path: Path) -> EmailPreview:
        order_id = self._extract_order_id(f"{parsed.subject}\n{parsed.body_text}")
        items = self._extract_items(parsed.body_text)
        previews: list[EmailAttachmentPreview] = []
        ignored: list[str] = []
        issues: list[str] = []
        for attachment in parsed.attachments:
            if Path(attachment.file_name).suffix.lower() != ".pdf":
                ignored.append(attachment.file_name)
                continue
            attachment_preview = self._preview_attachment(attachment)
            previews.append(attachment_preview)
            if not attachment_preview.valid:
                issues.append(
                    f"Adjunto inválido: {attachment.file_name} ({attachment_preview.error})."
                )

        matched = self._find_exact_order(order_id)
        if not order_id:
            issues.append("No se detectó un número de pedido.")
        if matched is None and not items:
            issues.append("No se detectaron productos y cantidades para crear un pedido.")

        email = _EMAIL_PATTERN.search(parsed.body_text)
        phone = _PHONE_PATTERN.search(parsed.body_text)
        customer = _CUSTOMER_PATTERN.search(parsed.body_text)
        return EmailPreview(
            source_path=source_path,
            fingerprint=parsed.fingerprint,
            message_id=parsed.message_id,
            subject=parsed.subject,
            sender=parsed.sender,
            received_at=parsed.received_at,
            order_id_candidate=order_id,
            customer_name=customer.group(1).strip()[:200] if customer else None,
            customer_email=email.group(0)[:320] if email else None,
            customer_phone=phone.group(1).strip()[:50] if phone else None,
            items=items,
            attachments=previews,
            ignored_attachments=ignored,
            matched_reference=matched,
            issues=issues,
            already_imported=self._ingestions.exists(parsed.fingerprint),
        )

    def commit(
        self,
        preview: EmailPreview,
        *,
        target_reference: OrderReference | None = None,
        raw_message: bytes | None = None,
        confirmed: bool = False,
    ) -> OrderReference:
        if not confirmed:
            raise EmailConfirmationRequired("Confirme la asociación antes de importar.")
        current = (
            self._reader.read_bytes(raw_message, source_name=preview.source_path.name)
            if raw_message is not None
            else self._reader.read(preview.source_path)
        )
        if current.fingerprint != preview.fingerprint:
            raise InvalidEmailImport("El archivo cambió después de la vista previa.")
        if self._ingestions.exists(preview.fingerprint):
            raise DuplicateEmailError("Este correo ya fue importado.")
        if any(not attachment.valid for attachment in preview.attachments):
            raise InvalidEmailImport("Hay documentos PDF inválidos que requieren revisión.")

        reference = target_reference or preview.matched_reference
        if reference is not None:
            order = self._orders.get(reference)
        else:
            order = self._new_order(preview)
            reference = OrderReference(order.source, order.source_order_id, order.store_id)

        attachment_by_digest = {
            hashlib.sha256(attachment.content).hexdigest(): attachment
            for attachment in current.attachments
            if Path(attachment.file_name).suffix.lower() == ".pdf"
        }
        existing_digests = {document.external_id for document in order.documents}
        documents = list(order.documents)
        created_paths: list[Path] = []
        try:
            for candidate in preview.attachments:
                if candidate.digest in existing_digests:
                    continue
                attachment = attachment_by_digest.get(candidate.digest)
                if attachment is None:
                    raise InvalidEmailImport("Un adjunto cambió después de la vista previa.")
                stored = self._documents.store(
                    reference, attachment, candidate.digest, candidate.document_type
                )
                if stored.created:
                    created_paths.append(stored.path)
                documents.append(
                    OrderDocument(
                        document_type=candidate.document_type,
                        external_id=candidate.digest,
                        file_name=candidate.file_name,
                        file_path=str(stored.path),
                    )
                )
            self._order_repository.save(order.model_copy(update={"documents": documents}))
            self._ingestions.create(
                EmailIngestion(
                    fingerprint=preview.fingerprint,
                    message_id=preview.message_id,
                    subject=preview.subject,
                    sender=preview.sender,
                    reference=reference,
                    attachment_count=len(preview.attachments),
                    created_at=datetime.now(UTC),
                )
            )
        except Exception:
            for path in created_paths:
                path.unlink(missing_ok=True)
            raise
        return reference

    def history(self, *, limit: int = 100) -> list[EmailIngestion]:
        return self._ingestions.list(limit=limit)

    def _find_exact_order(self, order_id: str | None) -> OrderReference | None:
        if not order_id:
            return None
        matches = [
            order
            for order in self._orders.search(query=order_id, limit=100)
            if order.source_order_id.casefold() == order_id.casefold()
        ]
        if len(matches) != 1:
            return None
        order = matches[0]
        return OrderReference(order.source, order.source_order_id, order.store_id)

    @staticmethod
    def _extract_order_id(text: str) -> str | None:
        match = _ORDER_PATTERN.search(text)
        return match.group(1).strip(".#:-")[:160] if match else None

    @staticmethod
    def _extract_items(body: str) -> list[OrderItem]:
        quantities: dict[str, int] = {}
        lines = [line.strip(" \t•-") for line in body.splitlines() if line.strip()]
        index = 0
        while index < len(lines):
            line = lines[index]
            match = _ITEM_PREFIX_PATTERN.match(line)
            name: str | None = None
            quantity: int | None = None
            if match:
                quantity, name = int(match.group(1)), match.group(2)
            else:
                match = _ITEM_SUFFIX_PATTERN.match(line)
                if match:
                    name, quantity = match.group(1), int(match.group(2))
                else:
                    product = _PRODUCT_PATTERN.match(line)
                    if product and index + 1 < len(lines):
                        count = _QUANTITY_PATTERN.match(lines[index + 1])
                        if count:
                            name, quantity = product.group(1), int(count.group(1))
                            index += 1
            if name and quantity and quantity <= 10_000:
                clean_name = re.sub(r"\s+", " ", name).strip(" .:;")[:300]
                if clean_name:
                    quantities[clean_name] = quantities.get(clean_name, 0) + quantity
            index += 1
        return [
            OrderItem(
                name=name,
                quantity=quantity,
                unit_price=Decimal("0"),
                total=Decimal("0"),
            )
            for name, quantity in quantities.items()
        ]

    @staticmethod
    def _preview_attachment(attachment: ParsedAttachment) -> EmailAttachmentPreview:
        digest = hashlib.sha256(attachment.content).hexdigest()
        error: str | None = None
        try:
            reader = PdfReader(BytesIO(attachment.content))
            if reader.is_encrypted:
                error = "PDF cifrado"
            elif not 1 <= len(reader.pages) <= 100:
                error = "cantidad de páginas fuera de rango"
        except Exception:
            error = "contenido PDF dañado"
        return EmailAttachmentPreview(
            file_name=attachment.file_name[:500],
            content_type=attachment.content_type[:160],
            size=len(attachment.content),
            digest=digest,
            document_type=EmailIngestionService._document_type(attachment.file_name),
            valid=error is None,
            error=error,
        )

    @staticmethod
    def _document_type(file_name: str) -> DocumentType:
        normalized = file_name.casefold()
        if "factura" in normalized or "invoice" in normalized:
            return DocumentType.INVOICE
        if "boleta" in normalized or "receipt" in normalized:
            return DocumentType.RECEIPT
        if "comprobante" in normalized or "payment" in normalized:
            return DocumentType.PAYMENT_PROOF
        if "etiqueta" in normalized or "label" in normalized:
            return DocumentType.SHIPPING_LABEL
        if "orden-compra" in normalized or "purchase" in normalized:
            return DocumentType.PURCHASE_ORDER
        return DocumentType.OTHER

    @staticmethod
    def _new_order(preview: EmailPreview) -> SalesOrder:
        if not preview.order_id_candidate or not preview.items:
            raise InvalidEmailImport(
                "Para crear un pedido se requieren número, productos y cantidades."
            )
        sender_domain = preview.sender.partition("@")[2].lower() or None
        fallback_name = preview.sender.partition("@")[0] or "Cliente por revisar"
        return SalesOrder(
            source="email",
            source_order_id=preview.order_id_candidate,
            store_id=sender_domain,
            status=OrderStatus.PENDING_REVIEW,
            placed_at=preview.received_at,
            customer=Customer(
                name=preview.customer_name or fallback_name,
                email=preview.customer_email or preview.sender or None,
                phone=preview.customer_phone,
            ),
            items=preview.items,
            currency="CLP",
            subtotal=Decimal("0"),
            grand_total=Decimal("0"),
            notes="Creado desde correo local; precios pendientes de revisión.",
        )

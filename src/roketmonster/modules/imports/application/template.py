"""Contrato visible de la plantilla oficial de pedidos."""

from roketmonster.modules.imports.domain.models import ImportField

OFFICIAL_TEMPLATE_COLUMNS: tuple[tuple[ImportField, str], ...] = (
    (ImportField.ORDER_ID, "Pedido"),
    (ImportField.PLACED_AT, "Fecha"),
    (ImportField.CUSTOMER_NAME, "Cliente"),
    (ImportField.CUSTOMER_EMAIL, "Correo"),
    (ImportField.CUSTOMER_PHONE, "Teléfono"),
    (ImportField.PRODUCT_NAME, "Producto"),
    (ImportField.SKU, "SKU"),
    (ImportField.QUANTITY, "Cantidad"),
    (ImportField.UNIT_PRICE, "Precio unitario"),
    (ImportField.LINE_TOTAL, "Total línea"),
    (ImportField.CURRENCY, "Moneda"),
    (ImportField.STATUS, "Estado"),
    (ImportField.STORE_ID, "Tienda"),
    (ImportField.NOTES, "Notas"),
)

OFFICIAL_TEMPLATE_MAPPING = dict(OFFICIAL_TEMPLATE_COLUMNS)

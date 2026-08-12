from roketmonster.modules.orders.domain.models import OrderStatus

STATUS_NAMES = {
    OrderStatus.DRAFT: "Borrador",
    OrderStatus.PENDING_REVIEW: "Pendiente",
    OrderStatus.CONFIRMED: "Confirmado",
    OrderStatus.PREPARING: "Preparando",
    OrderStatus.READY: "Listo",
    OrderStatus.SHIPPED: "Enviado",
    OrderStatus.DELIVERED: "Entregado",
    OrderStatus.CANCELLED: "Cancelado",
}

EVENT_NAMES = {
    "order_created": "Pedido creado",
    "status_changed": "Estado actualizado",
    "details_updated": "Datos editados",
    "order_archived": "Pedido archivado",
}

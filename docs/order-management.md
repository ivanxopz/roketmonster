# Gestión operativa de pedidos

## Búsqueda y filtros

El panel busca por identificador, cliente, correo, teléfono, producto o SKU y permite
filtrar por estado. Los caracteres `%` y `_` se interpretan literalmente. En una
prueba local con 1.000 pedidos, una búsqueda específica tardó menos de 10 ms.

## Ficha del pedido

La ficha separa información general, productos y seguimiento. Permite corregir los
datos del cliente y las notas, o cambiar el estado. Cada escritura solicita una
confirmación explícita y actualiza inmediatamente los indicadores y el listado.

## Trazabilidad

El historial conserva creación, cambios de estado y ediciones de datos en orden
cronológico. Los conectores futuros deberán usar los mismos servicios para evitar
actualizaciones sin auditoría.

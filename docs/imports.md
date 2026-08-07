# Importación de pedidos

## Flujo seguro

1. Seleccionar un archivo `.csv` UTF-8 o `.xlsx` sin macros, o arrastrarlo sobre
   cualquier parte de la ventana de ROKETMONSTER.
2. Revisar encabezados, muestra de filas y mapeo sugerido.
3. Corregir el mapeo y validar todas las filas.
4. Revisar errores y pedidos que ya existen.
5. Confirmar para guardar el lote en una sola transacción.

Si existe un error, no se guarda ningún pedido. Un pedido existente se actualiza
de forma idempotente y conserva su trazabilidad.

## Campos mínimos

- Identificador y fecha del pedido.
- Nombre del cliente.
- Producto y cantidad.
- Precio unitario o total de la línea.

Correo, teléfono, SKU, moneda, estado, tienda y notas son opcionales. Varias filas
con el mismo identificador y tienda se convierten en un pedido con varios productos.

## Límites

- 10 MB por archivo.
- 10.000 filas y 100 columnas.
- No admite `.xls`, `.xlsm`, macros ni fórmulas.
- Los CSV deben usar UTF-8; detecta coma, punto y coma, tabulador o barra vertical.
- El arrastre admite exactamente un archivo local por vez y nunca confirma la
  importación automáticamente.

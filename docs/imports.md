# Importación de pedidos

## Flujo seguro

1. Descargar la plantilla oficial, completar una fila por producto y guardarla
   como `.xlsx`; también puede usarse un `.csv` UTF-8 o `.xlsx` externo.
2. Elegir el archivo o arrastrarlo sobre cualquier parte de ROKETMONSTER.
3. Revisar la muestra y el resultado automático. El mapeo manual permanece
   plegado y solo se utiliza si el archivo externo tiene nombres diferentes.
4. Revisar errores y pedidos que ya existen.
5. Confirmar para guardar el lote en una sola transacción.

La confirmación se ejecuta fuera del hilo visual y muestra una barra de actividad.
Los controles se bloquean durante la operación para impedir envíos duplicados, pero
la ventana continúa respondiendo.
La validación consulta pedidos existentes en bloques de hasta 500 por tienda y
canal; no carga clientes, productos ni documentos para comprobar una identidad.

Si existe un error, no se guarda ningún pedido. Un pedido existente se actualiza
de forma idempotente y conserva su trazabilidad.

## Campos mínimos

- Identificador y fecha del pedido.
- Nombre del cliente.
- Producto y cantidad.
- Precio unitario o total de la línea.

Correo, teléfono, SKU, moneda, estado, tienda y notas son opcionales. Varias filas
con el mismo identificador y tienda se convierten en un pedido con varios productos.
La plantilla contiene las 14 columnas admitidas y una hoja separada de instrucciones;
sus encabezados coinciden exactamente con los utilizados para importar y exportar.

## Límites

- 10 MB por archivo.
- 10.000 filas y 100 columnas.
- No admite `.xls`, `.xlsm`, macros ni fórmulas.
- Los CSV deben usar UTF-8; detecta coma, punto y coma, tabulador o barra vertical.
- El arrastre admite exactamente un archivo local por vez y nunca confirma la
  importación automáticamente.

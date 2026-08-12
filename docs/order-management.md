# Gestión operativa de pedidos

## Búsqueda y filtros

El panel busca por identificador, cliente, correo, teléfono, producto o SKU y permite
filtrar por estado. Los caracteres `%` y `_` se interpretan literalmente. En una
prueba local con 1.000 pedidos, una búsqueda específica tardó menos de 10 ms.

## Ficha del pedido

La ficha separa información general, productos y seguimiento. Permite corregir los
datos del cliente y las notas, o cambiar el estado. Cada escritura solicita una
confirmación explícita y actualiza inmediatamente los indicadores y el listado.

## Archivo masivo por estado

El botón **Sacar de la vista** se habilita únicamente al elegir un estado específico.
Opera sobre todos los pedidos visibles después de aplicar estado y búsqueda; por eso el
operador debe revisar el contador antes de confirmar. ROKETMONSTER crea primero un Excel
con resumen, ventas, productos, cantidades, fecha del pedido más antiguo y fecha de retiro.
Después marca el lote como archivado y lo excluye del panel sin eliminarlo de SQLite.
Al terminar abre automáticamente el Excel, mantiene su ruta visible en el panel y ofrece
el botón **Abrir carpeta**. Si Windows no puede abrir el archivo, abre la carpeta como
alternativa.

El botón permanente **Abrir carpeta de respaldos**, ubicado en la cabecera del panel,
permite acceder a todos los archivos aunque aún no se haya archivado durante la sesión.

El libro utiliza una sola tabla con su filtro nativo. No se superponen filtros de hoja y
tabla, porque Excel considera esa combinación inválida y repara el archivo al abrirlo.

Los respaldos se organizan automáticamente en
`data/order_archives/AÑO/MES` y cada ejecución utiliza un nombre único. Si el Excel no
puede crearse, ningún pedido se retira de la visual.

## Trazabilidad

El historial conserva creación, cambios de estado, ediciones y archivado en orden
cronológico. Los conectores futuros deberán usar los mismos servicios para evitar
actualizaciones sin auditoría.

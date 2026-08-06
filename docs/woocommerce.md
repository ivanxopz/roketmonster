# Conexión WooCommerce

La Iteración 10 incorpora el primer canal directo de comercio electrónico. Usa
WooCommerce REST API v3 exclusivamente para leer y normalizar pedidos; nunca crea,
edita ni elimina información en la tienda.

## Crear claves de solo lectura

1. En WordPress abra **WooCommerce > Ajustes > Avanzado > REST API**.
2. Pulse **Añadir clave**, seleccione un usuario con acceso a pedidos y asigne
   permisos **Lectura**.
3. Copie Consumer Key (`ck_...`) y Consumer Secret (`cs_...`) antes de cerrar.
4. En ROKETMONSTER abra **WooCommerce** e ingrese la URL HTTPS raíz de la tienda.
5. Ingrese ambas claves, guarde y use **Probar conexión**.
6. Pulse **Previsualizar 50**, revise nuevos, actualizaciones y pedidos omitidos;
   confirme solamente cuando el lote sea correcto.

WooCommerce documenta la [generación de claves](https://developer.woocommerce.com/docs/apis/rest-api/)
y la [autenticación HTTPS](https://developer.woocommerce.com/docs/apis/rest-api/authentication).

## Normalización

- El ID interno de WooCommerce forma la identidad estable del pedido.
- Cliente, correo, teléfono, fecha UTC, moneda, productos, SKU, cantidades,
  precios, despacho, descuentos y total se convierten al modelo universal.
- Los estados pendientes, en proceso, completados y cancelados se traducen al
  flujo operativo de ROKETMONSTER.
- La API pagina hasta 50 pedidos por consulta. Repetir una importación actualiza el
  mismo pedido y conserva la trazabilidad, sin duplicarlo.

## Seguridad y documentos

- Solo se acepta HTTPS con verificación TLS; las redirecciones se rechazan para no
  reenviar accidentalmente el encabezado de autenticación.
- Las claves se guardan en el gestor seguro de Windows y nunca aparecen en URL,
  archivos, Git ni mensajes de error.
- Cada respuesta tiene un límite de 10 MB.
- WooCommerce base no estandariza facturas PDF. Si un complemento expone una URL
  en metadatos de factura o boleta, se registra solo cuando pertenece al mismo
  dominio HTTPS; el archivo no se descarga automáticamente.

La estructura oficial de pedidos está descrita en la
[API Orders v3](https://developer.woocommerce.com/docs/apis/rest-api/v3/orders/).

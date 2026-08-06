# Conexión Mercado Libre

La Iteración 11 integra ventas de Mercado Libre mediante OAuth 2.0, PKCE y el
contrato universal de canales. ROKETMONSTER solicita alcance `read`, conserva
tokens en el gestor seguro de Windows y nunca modifica publicaciones, ventas ni
mensajes del vendedor.

## Registrar la aplicación

1. Cree una aplicación en **Mercado Libre Developers > Mis aplicaciones**.
2. Configure una Redirect URI HTTPS fija bajo un dominio controlado por usted.
3. Habilite PKCE, lectura y acceso offline; no habilite escritura para este flujo.
4. En ROKETMONSTER abra **Mercado Libre** e ingrese App ID, Secret Key y la misma
   Redirect URI exacta.
5. Pulse **Guardar aplicación** y luego **Autorizar vendedor**.
6. Inicie sesión con un usuario administrador. Al terminar, copie la URL HTTPS
   completa mostrada por el navegador y péguela en ROKETMONSTER.
7. Pruebe la conexión, previsualice 50 ventas y confirme el lote revisado.

Mercado Libre exige Authorization Code server-side y una URI HTTPS exacta. El
MVP usa pegado de la URL final porque una aplicación de escritorio no posee un
callback HTTPS público. Una distribución posterior puede reemplazar esta entrada
manual por un callback alojado sin modificar pedidos, UI ni normalización.

Consulte la [autenticación oficial](https://developers.mercadolibre.cl/es_ar/como-empezar/autenticacion-y-autorizacion)
y el [registro de aplicaciones](https://developers.mercadolibre.cl/es_ar/api-docs-es/crea-una-aplicacion-en-mercado-libre-es).

## Datos normalizados

- ID de venta y vendedor, fecha UTC, estado, moneda y total.
- Nombre, correo y teléfono del comprador cuando la API los autoriza.
- Publicación, SKU, variante, cantidad, precio unitario y total por línea.
- Hasta 50 resultados por página, ordenados desde los más recientes.
- Actualización idempotente: una venta ya registrada no se duplica.

## Tokens y facturas

- El access token se renueva antes de expirar. Mercado Libre rota el refresh token
  en cada uso; el reemplazo se guarda dentro de la misma sección crítica para
  impedir renovaciones simultáneas.
- Tokens y Secret Key nunca aparecen en URL, logs, Git ni mensajes de error.
- Para cada pack se consultan los `fiscal_documents` disponibles. Solo se registra
  metadata de PDF y su endpoint oficial; esta iteración no descarga el archivo.
- Estos documentos son facturas cargadas previamente por el vendedor; la API no
  garantiza una boleta para cada venta. En Mercado Libre Chile, algunos envíos
  Full tampoco pueden usar este recurso.

Detalles: [facturas fiscales por pack](https://developers.mercadolibre.cl/es_ar/publica-productos/cargar-factura)
y [búsqueda de ventas](https://developers.mercadolibre.cl/en_us/manage-sales).

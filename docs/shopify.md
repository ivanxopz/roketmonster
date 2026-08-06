# Conexión Shopify

ROKETMONSTER consulta pedidos mediante Shopify Admin GraphQL `2026-07`. La
integración es de solo lectura y siempre separa consulta, vista previa y
confirmación humana.

## Preparación

1. Cree una app personalizada para la tienda desde Shopify Admin.
2. Conceda únicamente `read_orders` e instale la app.
3. Copie el dominio permanente `tienda.myshopify.com` y el Admin API access token.
4. En ROKETMONSTER abra **Shopify**, guarde ambos valores y pruebe la conexión.
5. Previsualice hasta 50 pedidos y confirme únicamente después de revisarlos.

El token se almacena en el gestor seguro del sistema operativo; no se escribe en
`.env`, SQLite, logs ni Git. El cliente acepta exclusivamente HTTPS hacia un host
`*.myshopify.com`, rechaza redirecciones y limita cada respuesta a 10 MB.

## Alcance y límites

- `read_orders` permite por defecto consultar los últimos 60 días. Históricos
  anteriores requieren el permiso adicional `read_all_orders` aprobado por Shopify.
- Nombre, correo y teléfono son datos protegidos. Si Shopify no los entrega, el
  pedido se importa con una identificación explícita de respaldo y sin inventarlos.
- Cada página contiene 50 pedidos mediante cursor GraphQL. Un pedido con más de
  100 líneas se omite y se informa para impedir una importación parcial silenciosa.
- Shopify no expone un PDF fiscal universal para cada pedido. Esta integración no
  crea facturas ni boletas; posteriormente podrá integrarse una app documental.

Fuentes oficiales: [consulta de pedidos](https://shopify.dev/docs/api/admin-graphql/latest/queries/orders),
[objeto Order y permisos](https://shopify.dev/docs/api/admin-graphql/latest/objects/Order),
[autenticación](https://shopify.dev/docs/api/usage/authentication) y
[datos protegidos](https://shopify.dev/docs/apps/launch/privacy-requirements).

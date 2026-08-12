# Seguridad

## Principios

- Nunca almacenar credenciales, tokens o documentos privados en Git.
- Solicitar el mínimo permiso posible a cada integración.
- Validar origen, tipo, tamaño y contenido de archivos importados.
- No registrar datos personales, tokens ni documentos completos en logs.
- Confirmar asociaciones dudosas e impresiones antes de ejecutarlas.
- Mantener cada conector aislado mediante contratos y límites de tiempo.
- No ejecutar HTML ni cargar recursos remotos de correos importados.
- Guardar solo documentos confirmados y una bitácora mínima; no conservar el EML.
- Guardar tokens OAuth en el gestor seguro del sistema, nunca en archivos JSON.
- Usar Gmail con `gmail.readonly`; no solicitar permisos para enviar, borrar o editar.
- Usar Microsoft Graph con `Mail.Read`; no solicitar `Mail.ReadWrite` ni `Mail.Send`.
- Validar host y protocolo de cada enlace de paginación entregado por un proveedor.
- Enviar claves WooCommerce solo mediante Basic Auth sobre HTTPS y rechazar redirecciones.
- No usar credenciales en query strings, aunque un proveedor ofrezca ese mecanismo alternativo.
- Proteger OAuth Mercado Libre con PKCE, `state` impredecible y comparación constante.
- Serializar la rotación de refresh tokens de uso único para evitar invalidaciones concurrentes.
- Enviar tokens Shopify solo en `X-Shopify-Access-Token`, nunca en URL o cuerpo GraphQL.
- Restringir Shopify al dominio permanente `*.myshopify.com` y rechazar redirecciones.
- Tratar nombre, correo y teléfono de compradores como datos protegidos y minimizarlos.
- Proteger OAuth Tiendanube con `state` impredecible y Redirect URL HTTPS exacta.
- Enviar el token Tiendanube solo en `Authorization: Bearer`, nunca como parámetro.
- Solicitar `read_orders`; no pedir `read_customers` ni permisos de escritura para este flujo.
- Proteger OAuth Jumpseller con `state`, Redirect URL HTTPS exacta y tokens fuera de archivos.
- Solicitar solo `read_orders` y `read_store`; no usar Login Key ni Auth Token de acceso total.
- Renovar access tokens Jumpseller bajo bloqueo para impedir carreras entre refresh tokens.
- Aislar fallos multicanal y persistir solo métricas y mensajes sanitizados de ejecución.
- Mantener la confirmación humana incluso cuando varias tiendas se importan en conjunto.
- Mostrar en el asistente solo estados y mensajes sanitizados; nunca valores de credenciales.
- Guardar datos empaquetados en `%LOCALAPPDATA%\ROKETMONSTER`, nunca en recursos temporales.
- No publicar ejecutables sin firma digital, hash de release y prueba en un segundo equipo.
- Detectar impresoras solo por acción del operador y no compartir sus nombres externamente.
- Aceptar por arrastre solo un archivo local CSV o XLSX y conservar la confirmación humana.
- Crear el respaldo XLSX antes de archivar un lote y neutralizar fórmulas en datos externos.

## Configuración local

Las variables de desarrollo se almacenan en `.env`, archivo ignorado por Git. El
repositorio solo contiene `.env.example` sin secretos.

## Reporte de vulnerabilidades

Mientras el proyecto sea privado, las vulnerabilidades deben registrarse como una
tarea privada y corregirse antes de publicar una versión.

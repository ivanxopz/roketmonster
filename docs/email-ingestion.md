# Importación de correos

La Iteración 7 incorpora un flujo local y universal para mensajes exportados como
`.eml`. No requiere contraseñas ni depende de Gmail, Outlook o una tienda concreta.

## Flujo operativo

1. Exporte o guarde el correo de venta como `.eml`.
2. Abra **Correo** y seleccione el archivo.
3. Revise número de pedido, productos, cantidades y documentos PDF.
4. Mantenga la asociación detectada o elija manualmente un pedido existente.
5. Confirme para crear/asociar el pedido y copiar los PDF validados.

Si se asocia a un pedido existente, sus productos, cantidades y cliente no se
reemplazan. Si se crea uno nuevo, los precios quedan en cero y pendientes de
revisión. Adjuntos que no sean PDF se informan, pero no se guardan.

## Controles

- Vista previa obligatoria y confirmación explícita.
- Huella SHA-256 del EML para impedir importaciones repetidas.
- Máximo 25 MB por correo, 20 adjuntos y 10 MB por adjunto.
- PDF legible, no cifrado y de 1 a 100 páginas.
- HTML convertido a texto sin cargar recursos remotos ni ejecutar contenido.
- Nombres y rutas saneados; documentos en `data/documents/`, ignorado por Git.
- Bitácora mínima: huella, remitente, asunto, pedido, cantidad y fecha. El EML
  completo no se conserva.

## Integraciones futuras

`OAuthMailboxConnector` define el contrato compartido por Gmail y Outlook. Ambos
adaptadores usan OAuth, permisos de lectura, paginación y almacenamiento seguro de
tokens, mientras el analizador y la confirmación permanecen independientes.

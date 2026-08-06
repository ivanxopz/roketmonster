# Conexión Gmail

La Iteración 8 agrega lectura directa de correos candidatos mediante Gmail API.
ROKETMONSTER no pide la contraseña: abre el navegador del sistema, usa OAuth 2.0
para aplicaciones de escritorio y solicita exclusivamente `gmail.readonly`.

## Preparación en Google Cloud

1. Cree o seleccione un proyecto en Google Cloud Console.
2. Active Gmail API.
3. Configure la pantalla de consentimiento y agregue las cuentas de prueba.
4. Cree un cliente OAuth de tipo **Aplicación de escritorio**.
5. Descargue el JSON y manténgalo fuera del repositorio.
6. En ROKETMONSTER abra **Gmail**, elija el JSON y pulse **Conectar Gmail**.

Google documenta el [flujo OAuth para escritorio](https://developers.google.com/identity/protocols/oauth2/native-app)
y la [configuración de Gmail API](https://developers.google.com/workspace/gmail/api/quickstart/python).

## Operación

- **Buscar ventas** consulta hasta 20 mensajes recientes con palabras asociadas a
  pedidos, boletas y facturas; spam y papelera quedan fuera.
- Cada mensaje se obtiene en formato EML dentro de memoria, pasa por el mismo
  validador de la importación local y nunca se guarda completo en disco.
- Las huellas ya confirmadas se omiten. El usuario revisa y confirma cada alta o
  asociación; Gmail no se modifica ni marca como leído.
- El token OAuth se guarda en el gestor de credenciales del sistema operativo.
  **Desconectar** intenta revocarlo en Google y siempre elimina la copia local.

## Publicación

Google clasifica `gmail.readonly` como alcance restringido. Las pruebas privadas
pueden utilizar usuarios de prueba, pero antes de distribuir la aplicación a
terceros se debe completar el proceso de verificación exigido por Google. Consulte
la [clasificación oficial de permisos](https://developers.google.com/workspace/gmail/api/auth/scopes).

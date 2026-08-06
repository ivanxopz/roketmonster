# Conexión Outlook

La Iteración 9 integra buzones Outlook, Hotmail y Microsoft 365 mediante MSAL y
Microsoft Graph. ROKETMONSTER usa una aplicación pública de escritorio, no solicita
contraseña ni client secret y pide únicamente el permiso delegado `Mail.Read`.

## Preparación en Microsoft Entra

1. Abra **Microsoft Entra admin center > App registrations > New registration**.
2. Elija los tipos de cuenta requeridos; `common` admite cuentas personales y de empresa.
3. En **Authentication**, agregue la plataforma móvil/escritorio y `http://localhost`.
4. En **API permissions**, agregue Microsoft Graph > Delegated > `Mail.Read`.
5. Copie **Application (client) ID**; no cree ni comparta un client secret.
6. En ROKETMONSTER abra **Outlook > Configurar OAuth**, ingrese Client ID y `common`.
7. Pulse **Conectar Outlook** y autorice en el navegador del sistema.

Microsoft describe el [flujo interactivo MSAL para escritorio](https://learn.microsoft.com/en-us/entra/msal/python/getting-started/acquiring-tokens)
y los [permisos para listar mensajes](https://learn.microsoft.com/en-us/graph/api/user-list-messages?view=graph-rest-1.0).

## Operación y seguridad

- Se consultan hasta 20 mensajes recientes de la bandeja de entrada por página.
- Cada mensaje se descarga como MIME solo a memoria, se normaliza con el mismo
  analizador EML y se descarta al abandonar la sesión.
- Los mensajes ya confirmados se omiten por su huella SHA-256.
- Los enlaces `@odata.nextLink` solo se aceptan por HTTPS desde `graph.microsoft.com`.
- Cada MIME conserva el límite de 25 MB y los PDF pasan las validaciones existentes.
- La caché MSAL se cifra mediante el gestor de credenciales de Windows.
- Desconectar elimina tokens locales. La revocación global también puede realizarse
  desde la configuración de privacidad o aplicaciones de la cuenta Microsoft.

Microsoft documenta la [obtención de mensajes en formato MIME](https://learn.microsoft.com/en-us/graph/outlook-get-mime-message).

# Conexión Jumpseller

ROKETMONSTER consulta pedidos mediante Jumpseller API `v1`. La integración usa
OAuth 2 de solo lectura y separa autorización, previsualización y confirmación.

## Preparación

1. Registre una aplicación desde **Apps** en la administración de Jumpseller.
2. Configure una Redirect URL HTTPS fija y copie el App ID y App Secret.
3. En ROKETMONSTER guarde esos tres datos y seleccione **Autorizar tienda**.
4. Jumpseller solicitará `read_orders` y `read_store`; no se pide escritura.
5. Tras aceptar, copie la URL completa de retorno y péguela en la aplicación.
6. Pruebe la conexión, previsualice 50 pedidos y confirme la importación.

`read_store` permite conservar el código estable de la tienda y evita colisiones
entre pedidos de tiendas diferentes. El secreto, access token y refresh token se
guardan en el gestor seguro del sistema; nunca se escriben en SQLite, logs o Git.

## Alcance y límites

- El access token vence normalmente en una hora. ROKETMONSTER lo renueva cinco
  minutos antes mediante refresh token y serializa la renovación.
- La API devuelve 50 objetos por defecto y acepta hasta 100. Este MVP usa 50 para
  una revisión humana manejable.
- Jumpseller limita a 20 solicitudes por segundo y 800 por minuto. El conector
  realiza una solicitud por página y no consulta documentos individualmente.
- Jumpseller dispone de referencias de documentos externos por pedido, pero este
  MVP no descarga ni interpreta esos enlaces como DTE chileno.

Fuentes oficiales: [OAuth y permisos](https://jumpseller.com/support/oauth-2/),
[API y límites](https://jumpseller.com/support/api/) y
[aplicaciones](https://jumpseller.com/support/apps/).

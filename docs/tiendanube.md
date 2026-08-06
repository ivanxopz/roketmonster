# Conexión Tiendanube

ROKETMONSTER consulta pedidos mediante la API REST `v1` de Tiendanube/Nuvemshop.
La integración es de solo lectura y separa autorización, previsualización y
confirmación humana.

## Preparación

1. Registre una aplicación en el portal de socios de Tiendanube.
2. Solicite únicamente el alcance `read_orders`.
3. Configure una Redirect URL HTTPS fija y copie el ID y secreto de la aplicación.
4. En ROKETMONSTER guarde esos tres datos y seleccione **Autorizar tienda**.
5. Tras aceptar, copie la URL completa de retorno y péguela en la aplicación.
6. Pruebe la conexión, previsualice hasta 50 pedidos y confirme la importación.

El secreto y token se almacenan en el gestor seguro del sistema operativo. El
flujo compara exactamente esquema, host y ruta de retorno, y valida un `state`
impredecible para impedir falsificación de la autorización. Los secretos nunca se
envían en la URL.

## Alcance y límites

- Tiendanube entrega un token que normalmente no vence; deja de ser válido si la
  aplicación se reinstala o desinstala.
- La API permite hasta 200 elementos por página y 10.000 resultados por consulta.
  ROKETMONSTER usa lotes de 50 y admite como máximo 200 páginas.
- `read_orders` permite leer los contactos incluidos en el pedido. El objeto de
  cliente ampliado solo aparece con `read_customers`, permiso que este MVP no pide.
- La integración no modifica pedidos ni genera documentos tributarios. Tampoco
  interpreta la NFe brasileña como boleta o factura chilena.

Fuentes oficiales: [autenticación y alcances](https://tiendanube.github.io/api-documentation/authentication),
[pedidos](https://tiendanube.github.io/api-documentation/resources/order) y
[paginación](https://tiendanube.github.io/api-documentation/v1/intro).

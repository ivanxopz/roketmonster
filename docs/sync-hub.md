# Central de sincronización

La central reúne WooCommerce, Mercado Libre, Shopify, Tiendanube y Jumpseller sin
acoplar sus implementaciones. Cada conector sigue funcionando y puede repararse
de forma independiente.

## Flujo operativo

1. Configure cada plataforma desde su pantalla propia.
2. Abra **Central multicanal** y seleccione **Verificar conexiones**.
3. Seleccione **Previsualizar novedades** para consultar 50 pedidos por canal.
4. Revise nuevos, existentes, observaciones y errores de cada plataforma.
5. Seleccione **Confirmar todos** para guardar únicamente lo revisado.

Las consultas se ejecutan en paralelo para reducir la espera. Los fallos quedan
aislados: una tienda sin configurar o temporalmente caída no impide revisar las
demás. La escritura SQLite y la confirmación se realizan de forma controlada.

## Bitácora

Cada verificación, vista previa e importación registra localmente canal, fecha,
resultado, pedidos encontrados, nuevos, existentes, observaciones y un mensaje
sanitizado. No almacena tokens, cuerpos de respuestas ni datos completos del
cliente. La información permanece en la tabla `channel_sync_runs`.

El botón consolidado no sincroniza correo, EML, Excel ni carga manual porque esos
flujos requieren selección o revisión de archivos por parte del operador.

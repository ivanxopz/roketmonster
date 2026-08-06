# Impresión y documentos PDF

## Flujo

1. Seleccionar un pedido.
2. Generar una ficha interna, lista de preparación o lista de despacho; también se
   puede abrir un PDF externo ya emitido.
3. Revisar visualmente todas las páginas en el visor integrado.
4. Exportar una copia o solicitar la detección de impresoras de ese computador.
5. Confirmar impresora y cantidad de copias.

Exportar e imprimir permanecen bloqueados hasta obtener una vista previa válida.
Cada intento queda registrado como previsualizado, exportado, impreso o fallido.

## Seguridad

- Los PDFs externos deben tener entre 1 y 100 páginas y un máximo de 50 MB.
- No se admiten documentos dañados, cifrados ni protegidos con contraseña.
- ROKETMONSTER no modifica el PDF externo.
- Las vistas previas se guardan localmente y están excluidas de Git.
- Un fallo de impresora queda auditado sin modificar el pedido.
- Los nombres de impresoras se consultan a Windows bajo demanda, no se empaquetan
  en el programa ni se transmiten a servicios externos.

## Alcance tributario

ROKETMONSTER no genera facturas ni boletas tributarias. Puede mostrar, exportar e
imprimir documentos emitidos previamente por una plataforma, el SII o un proveedor
autorizado. Los documentos generados por ROKETMONSTER indican expresamente que son
operativos internos y que no constituyen un DTE.

## Ejemplos ficticios

- [Ficha interna](../output/pdf/roketmonster-order_sheet-sample.pdf)
- [Lista de preparación](../output/pdf/roketmonster-picking_list-sample.pdf)
- [Lista de despacho](../output/pdf/roketmonster-dispatch_list-sample.pdf)

Los ejemplos se regeneran con `python scripts/generate_pdf_samples.py`.

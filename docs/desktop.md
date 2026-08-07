# Aplicación de escritorio

## Pantallas

- **Pedidos:** tablero siempre visible con indicadores, filtros, productos, canal
  de origen y acceso a la ficha detallada de todas las fuentes.
- **Importar archivo:** plantilla descargable, arrastre, revisión automática,
  configuración avanzada plegada y confirmación.
- **Registro manual:** captura mínima de pedido, cliente y producto.

## Decisiones técnicas

La presentación utiliza PySide6 y solo consume servicios de aplicación. No conoce
SQLAlchemy, tablas ni reglas de importación. El arranque ensambla dependencias y
aplica Alembic antes de mostrar la ventana; al cerrar libera explícitamente SQLite.

Los mensajes de confirmación protegen toda escritura iniciada desde la interfaz.
Los datos permanecen locales mientras no se configure un conector externo.
El panel carga hasta 1.000 filas con señales y repintado suspendidos; evita el
autoajuste por contenido y conserva Cliente y Productos como columnas elásticas.

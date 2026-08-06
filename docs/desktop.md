# Aplicación de escritorio

## Pantallas

- **Pedidos:** listado común con fecha, cliente, estado, unidades, total y origen.
- **Importar archivo:** selección, vista previa, mapeo, validación y confirmación.
- **Registro manual:** captura mínima de pedido, cliente y producto.

## Decisiones técnicas

La presentación utiliza PySide6 y solo consume servicios de aplicación. No conoce
SQLAlchemy, tablas ni reglas de importación. El arranque ensambla dependencias y
aplica Alembic antes de mostrar la ventana; al cerrar libera explícitamente SQLite.

Los mensajes de confirmación protegen toda escritura iniciada desde la interfaz.
Los datos permanecen locales mientras no se configure un conector externo.

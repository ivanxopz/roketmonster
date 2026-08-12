# Aplicación de escritorio

## Pantallas

- **Pedidos:** tablero siempre visible con indicadores, filtros, productos, canal
  de origen y acceso a la ficha detallada de todas las fuentes.
- **Inicio y configuración:** selector central que muestra en el mismo apartado
  el flujo completo de Excel, registro manual, correo o tienda elegida.
- **Impresión:** preparación, vista previa y envío controlado a impresoras locales.

## Decisiones técnicas

La presentación utiliza PySide6 y solo consume servicios de aplicación. No conoce
SQLAlchemy, tablas ni reglas de importación. El arranque ensambla dependencias y
aplica Alembic antes de mostrar la ventana; al cerrar libera explícitamente SQLite.

Los mensajes de confirmación protegen toda escritura iniciada desde la interfaz.
Los datos permanecen locales mientras no se configure un conector externo.
Los diez módulos operativos están integrados en el centro de configuración; el
usuario vuelve al resumen con un único botón y la navegación principal no cambia.
El panel carga hasta 1.000 filas con señales y repintado suspendidos; evita el
autoajuste por contenido y conserva Cliente y Productos como columnas elásticas.

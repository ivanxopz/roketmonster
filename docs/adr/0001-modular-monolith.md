# ADR-0001: monolito modular

- **Estado:** aceptado
- **Fecha:** 2026-08-06

## Contexto

El producto debe ser instalable por usuarios no técnicos y admitir integraciones
reemplazables sin la complejidad operativa de microservicios.

## Decisión

Se construirá un monolito modular con dominio independiente, puertos de aplicación
y adaptadores de infraestructura. Todos los módulos se desplegarán juntos, pero
respetarán límites comprobables mediante pruebas.

## Consecuencias

- Instalación, respaldo y diagnóstico simples.
- Cambios locales por integración.
- Menos infraestructura y menos puntos de fallo.
- Será necesario vigilar dependencias entre módulos durante las revisiones.

# Seguridad

## Principios

- Nunca almacenar credenciales, tokens o documentos privados en Git.
- Solicitar el mínimo permiso posible a cada integración.
- Validar origen, tipo, tamaño y contenido de archivos importados.
- No registrar datos personales, tokens ni documentos completos en logs.
- Confirmar asociaciones dudosas e impresiones antes de ejecutarlas.
- Mantener cada conector aislado mediante contratos y límites de tiempo.
- No ejecutar HTML ni cargar recursos remotos de correos importados.
- Guardar solo documentos confirmados y una bitácora mínima; no conservar el EML.

## Configuración local

Las variables de desarrollo se almacenan en `.env`, archivo ignorado por Git. El
repositorio solo contiene `.env.example` sin secretos.

## Reporte de vulnerabilidades

Mientras el proyecto sea privado, las vulnerabilidades deben registrarse como una
tarea privada y corregirse antes de publicar una versión.

# ROKETMONSTER

Aplicación de escritorio para registrar, normalizar y seguir pedidos provenientes
de tiendas en línea, correo, Excel/CSV o carga manual.

## Objetivo

Ofrecer un flujo común de pedidos sin depender de una plataforma específica. Una
integración dañada debe poder repararse o desactivarse sin afectar el registro
manual, otras tiendas, documentos o impresión.

## Fuentes previstas

- Shopify, WooCommerce, Mercado Libre, Tiendanube y Jumpseller.
- Correo mediante autorización segura.
- Excel y CSV con mapeo reutilizable de columnas.
- Registro y asociación manual de documentos.

## Arquitectura

ROKETMONSTER es un monolito modular. Se distribuye como una aplicación, pero sus
módulos respetan dependencias explícitas:

```text
UI / API -> application -> domain <- infrastructure
```

El dominio no conoce tiendas, correo, Excel, base de datos, impresoras ni Electron.
Cada tecnología externa implementa un contrato reemplazable.

## Estado

La Iteración 2 incorpora configuración segura, modelo universal de pedidos,
contrato para canales de venta, persistencia SQLite, migraciones y trazabilidad.
Todavía no incluye interfaz ni conectores reales.

## Pruebas

Con el entorno de desarrollo instalado:

```powershell
$env:PYTHONPATH = "src"
python -m unittest discover -s tests -v
```

## Base de datos

SQLite es el almacenamiento local predeterminado. El esquema se aplica con:

```powershell
alembic upgrade head
```

Los módulos consumen `OrderRepository`; no dependen directamente de SQLite o
SQLAlchemy. Esto permite incorporar PostgreSQL sin reescribir el dominio.

## Seguridad

No se incluyen credenciales, datos de clientes ni código privado de VANSTAMP.
Consulta [SECURITY.md](SECURITY.md) antes de implementar integraciones.

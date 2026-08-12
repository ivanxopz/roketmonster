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

La Iteración 24 incorpora configuración segura, modelo universal, persistencia
SQLite, interfaz de escritorio, trazabilidad, impresión con vista previa e
importación de correos `.eml`, tanto locales como desde Gmail con OAuth y permiso
de solo lectura. Outlook, Hotmail y Microsoft 365 utilizan el mismo flujo mediante
Microsoft Graph. WooCommerce es el primer canal directo de tiendas, mediante REST
v3 de solo lectura, vista previa de 50 pedidos e importación idempotente. Mercado
Libre agrega OAuth con PKCE, rotación de tokens, ventas paginadas y referencias a
facturas fiscales disponibles. Shopify utiliza Admin GraphQL `2026-07`, cursor,
permiso mínimo `read_orders` y tolerancia explícita a datos protegidos ausentes.
Tiendanube agrega OAuth con `state`, API REST `v1`, paginación acotada e importación
idempotente sin solicitar permisos de escritura ni acceso ampliado a clientes.
Jumpseller suma OAuth con access y refresh token, identidad estable de tienda,
API `v1` y lotes idempotentes de 50 pedidos sin permisos de escritura.
La central multicanal verifica las cinco plataformas en paralelo, consolida una
vista previa y registra cada resultado sin permitir que un fallo detenga al resto.
El inicio guiado permite elegir entre diez fuentes y abrir el módulo correcto sin
duplicar configuraciones ni acceder a credenciales desde la interfaz central.
La versión 0.2.7 agrega un paquete portable reproducible para Windows x64, con
icono propio, metadatos y datos persistentes fuera del ejecutable.
El panel muestra siempre los pedidos de todas las fuentes, incluidos productos y
canal; las impresoras locales solo se enumeran cuando el operador lo solicita.
Los archivos CSV y XLSX pueden arrastrarse sobre cualquier parte de la ventana;
la aplicación abre la vista previa y conserva la confirmación obligatoria.
La importación incluye una plantilla Excel oficial, revisión automática y un
mapeo manual plegado que solo aparece cuando el archivo externo lo necesita.
Los lotes se escriben de forma masiva en segundo plano con actividad visible, de
modo que una importación grande no bloquea la ventana.
La detección de pedidos existentes consulta bloques de hasta 500 identidades y
evita el patrón N+1 tanto en Excel/CSV como en los canales de venta.
El panel suspende señales y repintado durante cargas grandes, utiliza anchos de
columna controlados y realiza un único refresco visual al finalizar.
Inicio y configuración integra las diez vías de ingreso en un único espacio de
trabajo; la barra lateral conserva solo Pedidos, Configuración e Impresión.

## Ejecutar la aplicación

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
roketmonster
```

Al iniciar, la aplicación crea la carpeta local de datos y aplica las migraciones
pendientes. Consulta la [guía de escritorio](docs/desktop.md).

La operación diaria y sus confirmaciones se describen en
[gestión de pedidos](docs/order-management.md).

El flujo de documentos y sus límites se detallan en
[impresión y PDF](docs/printing.md).

La detección de pedidos, productos y PDF desde correo se explica en
[importación de correos](docs/email-ingestion.md).

La autorización, privacidad y preparación de Google Cloud se describen en
[conexión Gmail](docs/gmail.md).

El registro de la aplicación Microsoft y su operación se explican en
[conexión Outlook](docs/outlook.md).

La generación de claves y el mapeo de pedidos se explican en
[conexión WooCommerce](docs/woocommerce.md).

La autorización del vendedor, el callback HTTPS y los límites documentales se
explican en [conexión Mercado Libre](docs/mercadolibre.md).

La creación de la app personalizada, permisos y límites se explican en
[conexión Shopify](docs/shopify.md).

El registro de la aplicación, autorización y límites se explican en
[conexión Tiendanube](docs/tiendanube.md).

El registro de aplicación, renovación de tokens y límites se explican en
[conexión Jumpseller](docs/jumpseller.md).

La operación consolidada y su bitácora se describen en
[central de sincronización](docs/sync-hub.md).

La ruta de primera configuración se explica en
[inicio y configuración](docs/onboarding.md).

La construcción, verificación y uso del ejecutable se detallan en
[paquete Windows](docs/windows-package.md).

## Importación tabular

El flujo separa previsualización, validación y confirmación. Reconoce encabezados
comunes en español e inglés, agrupa las líneas de un mismo pedido y avisa si el
pedido ya existe antes de actualizarlo. Consulta la [guía de importación](docs/imports.md).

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

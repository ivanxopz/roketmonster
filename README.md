# ROKETMONSTER

**Control de pedidos multicanal para pequeños comercios, reunido en una aplicación de escritorio.**

ROKETMONSTER recibe pedidos desde tiendas, correo, Excel/CSV o registro manual; los
normaliza en un único modelo y permite buscarlos, seguir su estado e imprimir documentos
operativos sin depender de una plataforma específica.

![Panel de pedidos con datos ficticios](docs/images/panel-pedidos.png)

> **Estado:** MVP funcional para Windows · versión 0.3.3 · repositorio privado en etapa de
> validación. Los datos visibles en las capturas son completamente ficticios.

## El problema que resuelve

Un comercio que vende por varios canales suele revisar portales, correos y planillas por
separado. Esto fragmenta la operación, duplica registros y vuelve difícil saber qué pedido
está pendiente, en preparación, listo o enviado. ROKETMONSTER crea una vista operativa común
sin exigir que todas las fuentes estén conectadas desde el primer día.

## Flujo operativo

1. **Ingresar:** conectar una fuente o cargar una planilla.
2. **Previsualizar:** revisar pedidos, productos, cantidades, documentos y avisos.
3. **Confirmar:** guardar únicamente lo aprobado por el operador.
4. **Gestionar:** buscar y actualizar pedidos desde un panel independiente del origen.
5. **Producir:** preparar listados, comprobantes internos o documentos ya emitidos.

![Centro unificado de configuración](docs/images/centro-configuracion.png)

## Fuentes admitidas

| Vía | Implementación del MVP | Control principal |
| --- | --- | --- |
| Excel / CSV | Plantilla oficial, detección de columnas, arrastre y carga por lotes | Vista previa y confirmación |
| Registro manual | Pedido, cliente, productos, cantidades y notas | Validación del modelo |
| Correo EML | Detección local de pedido, productos y PDF adjunto | El correo original no se conserva |
| Gmail | OAuth y búsqueda de candidatos | Permiso `gmail.readonly` |
| Outlook / Microsoft 365 | Microsoft Graph y selección de candidatos | Permiso `Mail.Read` |
| WooCommerce | REST API v3 | Credenciales sobre HTTPS y solo lectura |
| Mercado Libre | OAuth con PKCE | Importación idempotente |
| Shopify | Admin GraphQL | Alcance mínimo `read_orders` |
| Tiendanube | OAuth y API REST | Alcance mínimo `read_orders` |
| Jumpseller | OAuth y API v1 | Alcances `read_orders` y `read_store` |

![Conexión Gmail de solo lectura](docs/images/conexion-gmail.png)

## Capacidades principales

- Panel consolidado con métricas, búsqueda, filtros y cambio rápido de estado por pedido.
- Archivo masivo por estado: crea un Excel trazable y retira el lote de la vista sin borrarlo.
- Apertura automática del respaldo, ruta persistente y acceso directo a su carpeta.
- Modelo universal que conserva fuente, comprador, productos, SKU, cantidades y totales.
- Estados trazables con historial de cambios y confirmación antes de modificar datos.
- Prevención de duplicados mediante identidades estables por tienda y pedido.
- Importación masiva con consultas por bloques y una única actualización visual.
- Central multicanal que aísla fallos: una integración caída no detiene las demás.
- Vista previa de impresión y detección de impresoras solo cuando el operador la solicita.
- Paquete portable reproducible para Windows x64.

## Arquitectura

El proyecto aplica un **monolito modular**: se distribuye como una sola aplicación, pero cada
capacidad mantiene contratos y dependencias explícitas. Así, un conector puede repararse o
reemplazarse sin revisar el dominio completo.

```text
Interfaz PySide6
      │
Casos de uso / servicios de aplicación
      │
Dominio universal de pedidos
      │
Adaptadores: SQLite · Excel/CSV · correo · APIs · PDF · impresión
```

Los módulos siguen la dirección `presentation → application → domain ← infrastructure`.
SQLite es el almacenamiento local predeterminado y Alembic mantiene sus migraciones. Los
repositorios son contratos reemplazables, por lo que una futura persistencia PostgreSQL no
requiere reescribir las reglas del negocio.

## Seguridad y privacidad

- Las credenciales OAuth se guardan en el almacén seguro del sistema, no en archivos JSON.
- `.env`, bases locales, documentos, logs y paquetes compilados están excluidos de Git.
- Los conectores solicitan permisos mínimos de lectura y validan HTTPS, host y redirecciones.
- Las importaciones separan previsualización, validación y confirmación.
- No se ejecuta HTML ni se descargan recursos remotos de correos importados.
- El proyecto no emite documentos tributarios: solo gestiona o imprime documentos existentes
  y comprobantes internos.

Consulta la [política de seguridad](SECURITY.md) antes de configurar integraciones reales.

## Rendimiento y calidad

La ruta de importación evita consultas N+1: verifica identidades en bloques de hasta 500
pedidos, escribe el lote en segundo plano y refresca la tabla una sola vez. La carga de 1.000
ventas ficticias fue validada de forma interactiva sin bloqueo perceptible después de esta
optimización. El resultado depende del equipo y del archivo utilizado.

La suite automatizada cubre dominio, persistencia, importación, correo, conectores, impresión
y componentes de escritorio.

```powershell
$env:PYTHONPATH = "src"
python -m pytest
python -m ruff check .
```

## Ejecutar en desarrollo

Requisitos: Windows, Python 3.11 o superior y PowerShell.

```powershell
git clone https://github.com/ivanxopz/roketmonster.git
cd roketmonster
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
roketmonster
```

Al iniciar, la aplicación crea sus datos locales y aplica las migraciones pendientes. Para
construir y verificar el paquete portable:

```powershell
.\scripts\build_windows.ps1
.\scripts\smoke_windows_package.ps1
```

## Documentación

- Operación: [escritorio](docs/desktop.md), [pedidos](docs/order-management.md),
  [importaciones](docs/imports.md), [impresión](docs/printing.md) y
  [central multicanal](docs/sync-hub.md).
- Correo: [EML](docs/email-ingestion.md), [Gmail](docs/gmail.md) y
  [Outlook](docs/outlook.md).
- Tiendas: [WooCommerce](docs/woocommerce.md),
  [Mercado Libre](docs/mercadolibre.md), [Shopify](docs/shopify.md),
  [Tiendanube](docs/tiendanube.md) y [Jumpseller](docs/jumpseller.md).
- Distribución: [paquete portable para Windows](docs/windows-package.md).

## Alcance actual

El MVP prioriza una operación local, verificable y recuperable. Antes de una publicación
abierta faltan firma digital del ejecutable, pruebas con comercios piloto y revisión legal de
licencia. No se incluyen credenciales, información real de clientes ni material de VANSTAMP.

## Autor

Diseñado y desarrollado por **Ivan Höger** — [@ivanxopz](https://github.com/ivanxopz).

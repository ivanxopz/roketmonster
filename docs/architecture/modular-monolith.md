# Monolito modular

## Regla de dependencias

```text
UI / API -> application -> domain <- infrastructure
```

El dominio no importa frameworks, almacenamiento ni SDK externos. Los conectores
implementan puertos definidos por la aplicación y transforman sus datos al modelo
canónico `SalesOrder`.

La interfaz PySide6 pertenece a `presentation/desktop` y consume casos de uso. La
raíz `bootstrap` ensambla repositorios, lectores y servicios al iniciar el programa.

El módulo `printing` separa composición ReportLab, validación pypdf, persistencia de
trabajos y acceso Qt a impresoras. Ningún adaptador de impresión modifica pedidos.

## Módulos previstos

```text
orders            Pedidos, productos, cantidades y estados
customers         Clientes y direcciones
imports           Excel, CSV y registro manual
email_ingestion   Correos y adjuntos
sales_channels    Tiendas y marketplaces
documents         Comprobantes, boletas, facturas y etiquetas
printing          PDFs, impresoras y cola de trabajos
audit             Historial y trazabilidad
settings          Configuración e integraciones
```

## Aislamiento de fallos

Una integración puede fallar o ser desactivada sin impedir que los demás canales
registren pedidos. Los adaptadores aplicarán límites de tiempo, reintentos
controlados y pruebas de conexión independientes.

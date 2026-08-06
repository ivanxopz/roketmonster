# Migraciones

Alembic versiona el esquema de datos. Para aplicar todas las migraciones:

```powershell
alembic upgrade head
```

Las migraciones deben revisarse y probarse con una base temporal antes de llegar a
usuarios. Nunca se modifica manualmente una base instalada.

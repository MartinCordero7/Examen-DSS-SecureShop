# Migraciones y adopción de datos existentes

El Compose principal crea volúmenes nuevos bajo el proyecto `secureshop`. Los Compose anteriores y sus volúmenes se mantienen. Las contraseñas en la inicialización de PostgreSQL solo toman efecto sobre volúmenes vacíos.

| Servicio | Historial | Migraciones |
| --- | --- | --- |
| Usuarios | typeorm_migrations | Esquema inicial, roles e índices, y 1796832000002-ValidateUserProcedure |
| Productos | alembic_version | 001_catalog, 002_reservations, 003_reservation_procedure y 004_catalog_controls |
| Órdenes | alembic_version | 001_orders, 002_order_procedure, 003_order_audit y 004_order_intents |

Los trabajos de migración son de ejecución única, con una cuenta que tiene `CREATE` en el esquema local y permisos sobre sus propios objetos. Las aplicaciones se inician después del éxito de la migración. Las revisiones iniciales fallan si un esquema anterior ya ocupa el destino. Así se evita que un arranque normal registre una revisión sin comprobar la estructura que la precede.

Si el propio proyecto Compose tenía volúmenes de datos antes de esta revisión, proporciona las credenciales originales en la primera ejecución de `credentials-init`. Este trabajo copia valores a los nuevos volúmenes de credenciales sin abrir las bases. Las contraseñas del servidor ya inicializado cambian únicamente mediante una operación de administración de PostgreSQL.

`004_order_intents` conserva los identificadores, claves y solicitudes canónicas de las filas legadas. Traslada los pendientes y fallos sin detalle a `order_intents` y deja las órdenes preparadas y sus ítems en las tablas originales. La migración aborta si detecta una cabecera marcada sin preparar que ya tiene ítems. En una actualización, ejecuta la migración con las escrituras de la versión anterior suspendidas y activa la nueva versión de Órdenes después de que termine.

## Incorporar un respaldo legado

1. Con las bases originales intactas, registra sus versiones, genera respaldos de cada una con `pg_dump --format=custom --no-owner --no-privileges` y prueba su restauración fuera de producción. Si el corte exige conservar escrituras recientes, usa una ventana de solo lectura y toma un respaldo nuevo al inicio de esa ventana.
2. Arranca únicamente `docker compose up -d users_db product_db orders_db`. Restaura Usuarios y Productos por separado con `pg_restore --no-owner --no-privileges`. Usa el administrador de cada destino para las extensiones aprobadas y el migrador del destino para que las tablas, índices y claves queden bajo su propiedad. Si un respaldo antiguo de Usuarios usa `uuid_generate_v4()`, conserva la extensión `uuid-ossp` durante la restauración o cambia esos defaults a `gen_random_uuid()` en la copia de ensayo. PostgreSQL 16 y 18 tienen `gen_random_uuid()` integrado.
3. En bases temporales adicionales, aplica las revisiones iniciales sobre un esquema vacío y contrasta `pg_dump --schema-only` contra el inventario de la copia legada. Revisa nombres y tipos de columnas, nulabilidad, defaults, índices únicos, restricciones, claves foráneas y recuento de filas. En Usuarios revisa en especial `token_version`, `avatar`, el nombre de columna `password`, los módulos, menús y asignaciones. En Productos compara contra la revisión `001_catalog`. Cualquier divergencia requiere una migración de alineación ensayada sobre la copia antes de marcar las revisiones iniciales.
4. Declara la revisión inicial de cada copia verificada. En Productos ejecuta `alembic stamp 001_catalog` como `products_migrator`. En Usuarios ejecuta el siguiente SQL como `users_migrator` solo si la copia coincide con el esquema inicial y carece de un historial previo que deba conservarse.

```sql
BEGIN;
CREATE TABLE typeorm_migrations (
  id serial PRIMARY KEY,
  timestamp bigint NOT NULL,
  name varchar NOT NULL
);
INSERT INTO typeorm_migrations (timestamp, name)
VALUES (1796832000000, 'InitialUsers1796832000000');
COMMIT;
```

5. Aplica `docker compose up --build -d`. Comprueba que los tres trabajos terminaron con código 0. Las revisiones restantes agregan el control de reservas a los productos existentes y conceden permisos a las cuentas de ejecución. Comprueba recuentos y rutas de lectura del legado. Rota los secretos antes de abrir el acceso al Gateway.

La reversión de una actualización con escrituras activas requiere preservar órdenes, reservas y su correspondencia. Para una recuperación, restaura copias validadas en destinos separados y concilia los UUID de operación antes del corte.

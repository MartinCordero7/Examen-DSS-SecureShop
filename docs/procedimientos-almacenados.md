# Procedimientos almacenados

Las migraciones crean los procedimientos mediante `CREATE PROCEDURE`. Los microservicios los invocan con `CALL` y parámetros enlazados. Son `SECURITY INVOKER`, fijan `search_path` a `pg_catalog` y cualifican las tablas de la aplicación. Se revoca la ejecución a `PUBLIC` y se concede al rol de ejecución de la base correspondiente. Los procedimientos participan en la transacción que abre cada aplicación. [PostgreSQL CREATE PROCEDURE](https://www.postgresql.org/docs/16/sql-createprocedure.html) · [PostgreSQL CALL](https://www.postgresql.org/docs/16/sql-call.html)

| Base | Procedimiento | Llamada activa | Migración |
| --- | --- | --- | --- |
| users_db | sp_validar_usuario(uuid, text), OUT jsonb | `UsersService.findActiveWithRoles` desde login y `JwtStrategy.validate` | `1796832000002-ValidateUserProcedure.ts` |
| product_db | sp_reservar_stock(uuid, jsonb) | `reserve` desde `POST /internal/v1/stock/reservations` | `003_reservation_procedure.py` |
| product_db | sp_validar_producto(uuid), OUT jsonb | `read_order_product` desde `GET /internal/v1/products/{id}/order-data` | `004_catalog_controls.py` |
| orders_db | sp_crear_orden(uuid, uuid, text, text, jsonb, jsonb), OUT uuid y boolean | `obtain_order` y `persist_snapshot` | `002_order_procedure.py` |

## Identidad de usuario

El procedimiento comprueba existencia, estado, borrado lógico y roles activos. El filtro de rol tipado es opcional. El login y la validación de sesión consultan la identidad actual para usar el mismo mecanismo con todos los roles permitidos por cada ruta. La versión de sesión sale del procedimiento solo para la comprobación interna del JWT. `GET /api/v1/auth/internal/me` devuelve UUID, nombre de usuario, correo y roles actuales a Productos y Órdenes cuando presentan el JWT del usuario y su credencial técnica. `GET /api/v1/auth/me` expone la identidad autenticada a través del Gateway. El procedimiento omite la contraseña y su hash.

## Reserva de inventario

La reserva valida un lote de UUID y cantidades, bloquea la operación y las filas de productos en orden de UUID y guarda la instantánea de nombre y precio antes de aumentar el contador de stock reservado. La transacción revierte el lote completo si una línea falla. El UUID de operación es idempotente y los cambios de contenido devuelven 409 mediante el SQLSTATE `SS409`. SQLAlchemy conserva la consulta de estado, la expiración, la confirmación y la liberación con los mismos bloqueos.

## Cabecera y detalle de orden

Una llamada con una instantánea SQL `NULL` crea una cabecera PENDIENTE o devuelve la orden existente para el mismo usuario, clave y contenido. Después de reservar, una segunda llamada recibe los detalles autorizados, exige que coincidan exactamente con los UUID y las cantidades solicitadas y guarda los detalles y su total. La aplicación verifica el resultado con `Decimal` y confirma la reserva solo después de que esa transacción termine. El importe histórico queda protegido contra cambios por reintentos. La clave foránea de los detalles pertenece a `orders_db`.

Órdenes valida primero la identidad por REST. La cabecera PENDIENTE proporciona el identificador estable de la reserva y de la reconciliación. La validación de productos en `product_db` ocurre en el `CALL sp_reservar_stock` antes de guardar el detalle comercial y confirmar la orden. La lectura técnica de `sp_validar_producto` tiene una ruta propia, mientras el lote de checkout utiliza la reserva atómica como validación de cada línea. [Correspondencia con la planificación](entrega.md)

La migración `003_order_audit.py` registra alta y transición en la misma transacción con el trigger `record_order_state`. La migración `004_catalog_controls.py` agrega la auditoría de antes y después del catálogo y la lectura técnica activa de producto.

## Verificación

Los archivos de `tests/integration/sql/` verifican llamadas reales y privilegios con transacciones revertidas. Las suites de repositorio comprueban que los UUID, roles y documentos JSONB se envían como parámetros del controlador. En un despliegue con roles de ejecución personalizados, el administrador del esquema debe conceder explícitamente `EXECUTE` de cada firma al rol local correspondiente, además de los permisos mínimos de las tablas usadas por ese procedimiento.

Las tres variantes Docker de `test_versioned_procedures_execute_under_local_runtime_roles` aprobaron y ejecutaron las cuatro firmas con las cuentas `users_app`, `products_app` y `orders_app`. Las pruebas E2E recorrieron la autenticación, la reserva por lote y la escritura de la orden mediante los caminos activos del código. La compra de demostración dejó dos detalles y una orden CONFIRMADA que se leyó por `verify-full` antes y después de reiniciar PostgreSQL. [JUnit](evidencias/validacion-integral/pytest.xml) · [Persistencia](evidencias/validacion-integral/persistencia.txt)

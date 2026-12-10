# Decisiones de arquitectura

## Propiedad de datos y redes

| Servicio | Puerto interno | Base propia | Red de la base | Cuenta de ejecución |
| --- | --- | --- | --- | --- |
| Usuarios, NestJS | 3001 | users_db | users-db | users_app |
| Productos, FastAPI | 8000 | product_db | products-db | products_app |
| Órdenes, FastAPI | 8001 | orders_db | orders-db | orders_app |

Cada red de base contiene el servicio propietario, su trabajo de migración y su instancia PostgreSQL. Cada red entre aplicaciones conecta un par, y el Gateway accede a cada servicio por su propia red. Los respectivos roles de administración y migración son `*_admin` y `*_migrator`. Las cuentas de ejecución carecen de permisos de DDL, acceso al historial de migraciones, privilegios de superusuario y acceso a bases ajenas. Las claves foráneas son locales. Los UUID de usuario y producto guardados en Órdenes son referencias externas.

Los trabajos demo de Usuarios y Productos se conectan únicamente a la base propietaria con la cuenta ordinaria. La inicialización de secretos no tiene red, escribe por volumen de destino y conserva los valores a través de reinicios. El verificador demo solo se conecta al Gateway por la red `edge`.

## Identidad y permisos técnicos

| Origen | Destino | Credencial | Operación habilitada |
| --- | --- | --- | --- |
| Cliente | Gateway y servicio de destino | JWT de acceso | Permisos RBAC de la ruta |
| Productos y Órdenes | Usuarios | JWT original y `X-Service-Credential` exclusivo por servicio | GET /api/v1/auth/internal/me con roles actuales |
| Órdenes | Productos | ORDER_READ_TOKEN, products:order-read | GET /internal/v1/products/{product_id}/order-data |
| Órdenes | Productos | ORDER_RESERVE_TOKEN, stock:reserve | POST /internal/v1/stock/reservations y GET /internal/v1/stock/reservations/{id} |
| Órdenes | Productos | ORDER_CONFIRM_TOKEN, stock:confirm | POST /internal/v1/stock/reservations/{id}/confirm |
| Órdenes | Productos | ORDER_RELEASE_TOKEN, stock:release | POST /internal/v1/stock/reservations/{id}/release |

Productos identifica al llamante técnico por la credencial `X-Service-Credential` y valida su alcance por ruta. Usuarios compara las dos credenciales de introspección y verifica también el JWT del usuario. Cada token técnico consta de 32 bytes aleatorios en el despliegue local. `order-data` usa `sp_validar_producto`; la compra toma sus precios de la reserva atómica para capturar precio y disponibilidad en el mismo momento.

## Confirmación y compensación

1. Órdenes valida la identidad con Usuarios y toma el UUID autenticado. Usa una restricción única por usuario y clave, con los artículos canónicos como contenido de la operación. El primer commit conserva la orden PENDIENTE y el UUID compartido con la reserva.
2. Productos bloquea el UUID de reserva y las filas de productos en orden de UUID. Valida todos los artículos antes de comprometer stock. Guarda el precio y el nombre, y aumenta `stock_reserved` de cada producto en una sola transacción.
3. Órdenes guarda los detalles y su total en una transacción local. El indicador `prepared` se vuelve durable antes de solicitar confirmación. Un bloqueo de la orden serializa un intento puntual entre solicitudes y reconciliadores.
4. Productos confirma, decrementa stock físico y stock reservado en un solo commit. Órdenes marca CONFIRMADA tras observar ese resultado. En solicitudes POST, 201 indica CONFIRMADA y 202 indica PENDIENTE.

La validación de identidad, la reserva de inventario y el registro de cabecera y detalle usan procedimientos PostgreSQL con parámetros enlazados. [Firmas y límites transaccionales](procedimientos-almacenados.md)

| Incidente | Recuperación y garantía |
| --- | --- |
| Usuarios no responde | La autorización falla con 503 antes de crear la orden. El cliente HTTP usa tiempos de espera y verificación del contrato |
| Productos responde con conflicto | La reserva atómica revierte todos los cambios. Órdenes cierra el UUID y devuelve 409 cuando observa la liberación |
| Timeout en la reserva o Productos caído | La orden durable queda pendiente. El reintento usa el mismo UUID. Otros artículos nunca quedan reservados de forma parcial |
| Error guardando detalles | Se revierte la transacción. Si la base responde y los detalles siguen sin confirmar, se graba la intención de abortar y se libera la reserva. Si el commit fue ambiguo, prevalece el progreso que quedó en PostgreSQL |
| Timeout durante confirmación | Se consulta el estado real antes de reintentar. Una confirmación persistida se conserva y finaliza la orden. Una liberación posterior devuelve CONFIRMADA y conserva el descuento anterior |
| Reinicio entre commits | El reconciliador recorre órdenes pendientes por próxima fecha de intento. Continúa con los datos durables y los mismos identificadores |
| Operación inconclusa | Tras cinco fallos de dependencia por fase, se detienen los intentos de reserva o confirmación y se solicita la compensación de forma espaciada. La conciliación continúa mientras se desconozca el resultado terminal |
| Reserva abandonada o liberación que llega primero | Productos expira las reservas abiertas a los cinco minutos. Liberar antes de que exista una reserva registra un marcador que impide una reserva tardía. Los estados terminales son idempotentes |

La consistencia es eventual durante interrupciones. La reserva y la orden tienen commits independientes. Si la confirmación de Productos tuvo éxito y Órdenes se cae antes de actualizar su estado, el stock puede aparecer descontado mientras la orden aún está PENDIENTE. La convergencia requiere recuperar ambos servicios y sus bases de datos. La restauración aislada a puntos temporales distintos exige conciliar las dos bases antes de reabrir escrituras. Conserva el historial de reservas y claves de idempotencia durante toda la vida operativa de las órdenes.

## Gateway y TLS

Nginx limita a 20 las conexiones concurrentes por cliente y registra tiempo UTC como segundos de época. Los servicios registran el identificador de solicitud y el actor autenticado en las peticiones protegidas con una marca UTC explícita.

El Gateway agrupa solicitudes por IP con un límite general de 20 por segundo y un límite de login de 10 por minuto, con ráfagas de 40 y 5. Usuarios mantiene un límite de cinco intentos de login por minuto. Para aplicarlo por cliente, acepta la IP reenviada únicamente de una dirección resuelta para el Gateway en su red compartida. El Gateway valida el identificador de solicitud, reenvía una lista cerrada de cabeceras, bloquea rutas internas y devuelve JSON para fallos de conexión con los upstreams. El máximo de cuerpo es 128 KiB en general, 32 KiB para órdenes y 8 KiB para login. El registro de acceso incluye método, familia de ruta, estado, latencia e identificador de solicitud.

El perfil principal usa HTTPS en el Gateway y entre aplicaciones. Nginx verifica el nombre Docker del upstream. Los clientes HTTPX requieren HTTPS y verifican CA y nombre, con redirecciones desactivadas. PostgreSQL rechaza TCP sin TLS en `pg_hba.conf`. Node usa una CA explícita y comprobación de identidad, y psycopg usa `verify-full`. La CA pública y cada clave de servidor se montan en volúmenes distintos. La clave emisora demo solo se monta en `tls-init`.

Con `SECURESHOP_DEMO=0`, provisiona `ca.crt` en el volumen `tls-ca` y cada par `server.crt` y `server.key` en el volumen `tls-<servicio>`. Usa una PKI confiable, SAN para los nombres Docker y para las direcciones de las comprobaciones de salud, y claves restrictivas. Para un dominio público, configura su terminación TLS y la confianza del proxy de entrada en un entorno dedicado. Los certificados demo se conservan entre reinicios y el inicializador verifica vigencia; renueva los certificados antes de su vencimiento.

Las órdenes guardan eventos locales de alta y transición mediante `record_order_state`. Los cambios de catálogo guardan los valores antes y después con el UUID del actor. Los roles de ejecución tienen `INSERT/SELECT` sobre las tablas de auditoría.

# Verificación de SecureShop

## Regresión y nuevas pruebas

Se conservaron las 73 pruebas anteriores. Los casos con permisos cambiados validan ahora las decisiones de la matriz y conservan los casos positivos para el rol autorizado. La ejecución local utilizó Node.js 24, Python 3.13 y PostgreSQL 18.3 temporal. Las unitarias Python utilizaron SQLAlchemy 2.1.10 y Pydantic 2.14.4 de la caché local, frente a las versiones 2.1.6 y 2.14.1 declaradas en las imágenes.

| Suite | Aprobadas | Fallidas | Pendientes |
| --- | ---: | ---: | ---: |
| Usuarios, Vitest unitarias y contrato de salud | 10 | 0 | 0 |
| Productos, Pytest unitarias | 11 | 0 | 0 |
| Órdenes, Pytest unitarias | 16 | 0 | 0 |
| Suite raíz con Usuarios y PostgreSQL sobre TLS | 25 | 0 | 30 |
| **Total** | **62** | **0** | **30** |

Las 30 pruebas pendientes incluyen las 26 anteriores y cuatro nuevas de TLS/privilegios PostgreSQL por contenedor y correlación entre servicios. El cliente del motor Docker devolvió `permission denied` al consultar `docker_engine` y `dockerDesktopLinuxEngine`. La sesión no pudo consultar los estados reales, iniciar el stack aislado, ejecutar `nginx -t` ni completar la compra desde el Gateway.

## Evidencia observada

| ID | Objetivo verificable | Evidencia y resultado |
| --- | --- | --- |
| AUTH-01 | Login genérico y cuotas por cuenta e IP | `attempt-window.spec.ts` probó ventanas independientes y capacidad acotada. `test_users_http.py` obtuvo 401 para credenciales inválidas y 429 al superar la cuota. |
| AUTH-02 | Firma, algoritmo, issuer, audience, tipo, expiración, identidad y revocación | Las variantes inválidas fueron rechazadas en HTTP sobre TLS. Logout y cambios de cuenta o rol se probaron contra Usuarios con PostgreSQL real. |
| AUTH-03 | Cabeceras de identidad no cambian el actor | Se envió un UUID y un rol falsos con JWT válido. Usuarios devolvió el propietario y rol auténticos. La ejecución contra Gateway queda pendiente. |
| AUTH-04 | Alta autorizada y unicidad | POST de un email duplicado devolvió 409. Login sin contraseña válida devolvió 401. |
| AUTH-06 | Perfil y lectura autorizada de Usuarios | Las pruebas HTTP rechazaron la lectura ajena, la administración por OPERADOR y las escrituras por CLIENTE. El perfil propio excluyó el hash. |
| AUTH-07 y AUTH-08 | Cuota de altas y asignación inicial CLIENTE | El alta privilegiada directa se rechazó, CLIENTE quedó asignado por servidor, el cambio de rol administrativo se aplicó por la ruta separada y la cuota devolvió 429. |
| IDENT-01 | JWT de usuario más credencial técnica independiente | `/auth/internal/me` respondió 200 con ambos y 401 si faltaba uno. Un token técnico solo tampoco autenticó la API administrativa. Los scopes de Product quedan pendientes en Docker. |
| SQL-01 | Parámetros enlazados y permisos de procedimientos | Vitest y Pytest verificaron consultas compiladas y parámetros. Los cuatro procedimientos se ejecutaron en PostgreSQL con sus cuentas runtime. |
| SQL-02 | Totales y estado de órdenes | PostgreSQL comprobó idempotencia, reserva asociada, precio histórico, subtotal y total. Pytest rechazó precio y datos de auditoría externos en el DTO. HTTP completo queda pendiente en Docker. |
| DB-01 | TLS verificado y mínimos privilegios | `verify-full` funcionó. PostgreSQL rechazó TCP en claro, el nombre incorrecto, DDL runtime y los seis accesos cruzados por privilegio. El aislamiento físico entre contenedores queda pendiente. |
| DB-02 | Última unidad sin sobreventa | Dos conexiones PostgreSQL ejecutaron la reserva concurrente en PostgreSQL 18.3. Una reservó y la otra recibió conflicto; se mantuvo stock 1 y reservado 1. |
| AUD-01 y AUD-03 | Evento local transaccional de orden, UTC y evidencia no modificable por runtime | Se comprobó el evento PENDIENTE con actor, orden y request ID. La cuenta runtime carecía de UPDATE/DELETE en las dos tablas de auditoría. |
| AUD-02 y AUD-04 | Valores previos/posteriores, actor individual y correlación | La unitaria de Product verificó que valores Decimal y UUID se agregan a la transacción antes del commit. El log de Usuarios conservó UUID, UTC e ID correlacionado sin incluir secretos de prueba. La prueba completa del flujo por Gateway queda pendiente. |
| TLS-01 | CA demo, verificación de nombre y rechazo de HTTP | Se generaron certificados distintos y se comprobaron su persistencia, una conexión válida y el rechazo de CA ajena, nombre incorrecto y HTTP contra un servidor TLS de prueba. También se ejecutó Usuarios por HTTPS con esa CA. El handshake Nginx queda pendiente. |
| API-01, API-02, GW-01, ORD-01, ORD-02 y ERR-01 | RBAC de catálogo y órdenes, límites, recuperación, errores | Las unidades verificaron DTO, UUID enlazados, clasificador DB y fallos simulados. Los 30 casos pendientes conservan las comprobaciones HTTP de Product/Order, aislamiento, throttling, fallos Docker y auditoría completa. |

Las migraciones TypeORM y la semilla de Usuarios se ejecutaron dos veces contra el PostgreSQL temporal. En Productos y Órdenes se ejecutó el SQL de las revisiones directamente mediante `psql` porque las imágenes y sus dependencias no pudieron iniciarse. Las verificaciones directas de PostgreSQL y la prueba de concurrencia se registran por separado de los recuentos de Vitest/Pytest.

## Replicabilidad

La raíz de trabajo tiene dos repositorios de origen anidados. Para probar el empaquetado se creó un repositorio temporal con 209 archivos de entrega, se ejecutó `git clone --no-local` y se verificó un árbol limpio sin repositorios anidados, `.env`, dependencias ni cachés. La [matriz original](SecureShop_Matriz_STRIDE_VFinal.docx) se incluyó sin alteración. Pasaron `docker compose -p secureshop-test-stride-clone config --quiet` y la validación del perfil `tools` desde el clon. `GATEWAY_PORT=18095 docker compose -p secureshop-test-stride-clone up --build -d` devolvió código 1 por permiso de acceso al motor. La inicialización desde volúmenes vacíos y la compra integral quedan pendientes.

## Reproducción integral

```bash
docker version
docker compose version
docker info
docker compose config --quiet
GATEWAY_PORT=18094 docker compose -p secureshop-test-stride up --build -d
docker compose -p secureshop-test-stride ps -a
docker compose -p secureshop-test-stride exec -T gateway nginx -t
docker compose -p secureshop-test-stride run --rm demo-verifier
docker compose -p secureshop-test-stride exec -T gateway cat /run/secureshop/ca/ca.crt > .secureshop-ca.crt
docker compose -p secureshop-test-stride run --rm demo-verifier --credentials
```

Con el escenario arriba y la contraseña ficticia de `demo.admin`, la suite raíz puede ejecutarse así.

```bash
export SECURESHOP_CA_FILE="$PWD/.secureshop-ca.crt"
export SECURESHOP_TEST_URL=https://127.0.0.1:18094
export SECURESHOP_TEST_ADMIN=demo.admin
read -rs -p 'Contraseña del administrador de prueba: ' SECURESHOP_TEST_ADMIN_PASSWORD
export SECURESHOP_TEST_ADMIN_PASSWORD
export SECURESHOP_TEST_STACK=1
export SECURESHOP_TEST_PROJECT=secureshop-test-stride
export SECURESHOP_TEST_JWT_SECRET="$(docker compose -p secureshop-test-stride exec -T users cat /run/secureshop/jwt/JWT_SECRET)"
python -m pytest -q tests
unset SECURESHOP_TEST_JWT_SECRET SECURESHOP_TEST_ADMIN_PASSWORD
docker compose -p secureshop-test-stride stop
```

El caso de identidad técnica directa se habilita únicamente al ejecutar la suite contra Usuarios en un entorno local directo de pruebas y establecer `SECURESHOP_TEST_DIRECT_IDENTITY`. El Gateway debe devolver 404 en esa ruta. Los casos que detienen contenedores exigen un proyecto con prefijo `secureshop-test-`. El verificador empaquetado usa la biblioteca estándar de Python instalada en su imagen.

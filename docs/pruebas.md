# Verificación de SecureShop

## Pruebas únicas consolidadas

La suite raíz se ejecutó en PowerShell con Python 3.13.13 y Pytest 9.0.2 sobre el entorno Compose del commit `a022a44467c1fb0ed9df5c418a4d3c7f68f3a9dd`. Recopiló 55 casos, con **54 aprobados, 0 fallidos y 1 omitido en 55,79 s**, código de salida 0. [Salida de Pytest](evidencias/validacion-integral/pytest.txt) · [JUnit](evidencias/validacion-integral/pytest.xml)

| Suite y tipo | Casos únicos aprobados | Fuente |
| --- | ---: | --- |
| Usuarios, Vitest unitarias | 8 | Ejecución nativa anterior y regresión de cierre |
| Usuarios, Vitest contrato HTTP | 2 | Ejecución nativa anterior y regresión de cierre |
| Productos, Pytest unitarias | 11 | Ejecución nativa anterior |
| Órdenes, Pytest unitarias | 16 | Ejecución nativa anterior |
| Raíz, políticas unitarias | 3 | Pytest Docker y regresión local |
| Raíz, contrato HTTP de Usuarios | 16 | 15 en Pytest Docker y 1 con evidencia nativa |
| Raíz, E2E de compra y catálogo | 16 | Pytest Docker |
| Raíz, integración en ejecución | 11 | Pytest Docker |
| Raíz, seguridad de Gateway, secretos y TLS | 8 | Pytest Docker |
| Raíz, verificación de infraestructura Compose | 1 | Pytest Docker y regresión local |
| **Total automatizado** | **92** | **0 fallidos y 0 pendientes** |

Los 62 aprobados de la fase anterior incluían 37 de las suites de servicio y 25 de la suite raíz. De los 54 aprobados en Docker, 24 repitieron casos aprobados y 30 ejecutaron los que estaban pendientes. El inventario usa suite, archivo, nombre y parámetro como clave. Las pruebas de servicio Python se reconstruyen por caso a partir del código validado y del total histórico aprobado. El inventario distingue las fuentes, sin presentar esa reconstrucción como un nuevo resultado JUnit. [Inventario de los 92 casos](evidencias/validacion-integral/casos.tsv)

`test_internal_identity_requires_service_secret_and_user_token` se omitió en Docker porque su URL debe apuntar directamente a Usuarios. Se cuenta como aprobada en la ejecución nativa anterior. El reporte de esa ejecución identifica la prueba funcional y la respuesta administrativa. Tres entradas del log HTTPS nativo corroboran los 401 y el 200 correlacionado en `/api/v1/auth/internal/me`. El Gateway bloqueó la ruta interna con 404 en un caso distinto. [Identidad nativa](evidencias/validacion-integral/identidad-nativa.txt) · [JUnit](evidencias/validacion-integral/pytest.xml)

En el cierre se volvieron a ejecutar las 10 pruebas de Usuarios y 9 casos raíz que funcionan sin Docker en el host. Las unitarias Python históricas se ejecutaron con SQLAlchemy 2.1.10 y Pydantic 2.14.4, frente a 2.1.6 y 2.14.1 declaradas en las imágenes. La repetición local de esas dos suites no llegó a ejecutar casos por dependencias ausentes y caché offline incompleta. Se mantienen sus resultados históricos. La suite integral Docker sí ejercitó los servicios construidos con sus dependencias declaradas.

## Replicabilidad y despliegue

El checkout validado se originó con `git clone --no-local` desde la instantánea de entrega de 209 archivos. Se comprobó HEAD y un estado Git limpio. El código de esta entrega se comparó por contenido, normalizando finales de línea en archivos de texto. La documentación y las evidencias se agregaron después. Una exportación limitada al índice final volvió a pasar `docker compose config --quiet` para la configuración principal y para el perfil `tools`. [Commit validado](evidencias/validacion-integral/commit.txt) · [Alcance de la entrega](entrega.md)

En PowerShell, `docker compose up --build -d --wait` levantó el proyecto aislado desde volúmenes nuevos y sin preparar `.env`. Las credenciales y certificados se generaron en la inicialización. Finalizaron con código 0 los tres migradores TypeORM/Alembic, las dos semillas ficticias y los dos inicializadores de secretos y TLS. Los tres servicios, sus tres bases y Nginx aparecieron saludables. La única publicación al host fue el Gateway en `127.0.0.1:18095`, puerto alternativo elegido para esa validación. [Contenedores](evidencias/validacion-integral/contenedores.txt) · [Nginx](evidencias/validacion-integral/nginx.txt)

`nginx -t` informó sintaxis correcta y configuración válida. Los cuatro endpoints de disponibilidad respondieron 200 por HTTPS. La comprobación de cierre con Python y la CA pública del entorno confirmó además que el Gateway rechazaba una CA no confiable y un nombre incorrecto, y devolvía 400 al intentar acceder en HTTP claro. En la ejecución manual, `curl.exe` con Schannel requirió `--ssl-revoke-best-effort` por la falta de información accesible de revocación de la CA local. Esa ejecución confirma confianza y nombre, con cobertura de revocación limitada. [TLS del Gateway](evidencias/validacion-integral/tls-gateway.txt)

## Compra, procedimientos y persistencia

El verificador por Gateway terminó con código 0. ADMIN creó un cliente y comprobó su rol CLIENTE. OPERADOR preparó el catálogo. El cliente seleccionó dos productos y creó la orden `1c7be771-9641-49df-9d1a-6ecd0c3d1732` por **13.83**. El verificador comprobó stock, repetición idempotente, consulta propia y rechazo de acceso ajeno, cambio de producto y asignación de roles. [Salida de la demostración](evidencias/validacion-integral/demostracion.txt)

El operador consultó `orders_db` con `orders_app`, `sslmode=verify-full` y un UUID enlazado mediante una variable de `psql`. La fila confirmó el mismo UUID, estado `CONFIRMADA`, dos detalles y suma de subtotales igual al total. Después de reiniciar solo `orders_db`, repitió la consulta y obtuvo la misma fila. [Persistencia](evidencias/validacion-integral/persistencia.txt)

Las tres variantes de `test_versioned_procedures_execute_under_local_runtime_roles` ejecutaron los cuatro procedimientos versionados con los roles de aplicación. Las variantes de TLS comprobaron `verify-full`, rechazo de PostgreSQL en claro y ausencia de privilegios administrativos o de creación en `public`. La prueba de red realizó nueve conexiones entre servicios y bases, con tres propias alcanzables y seis ajenas bloqueadas. La compra concurrente de la última unidad produjo un 201 y un 409. Se verificaron recuperación de Órdenes tras reinicio y expiración idempotente de la reserva. [JUnit](evidencias/validacion-integral/pytest.xml) · [Procedimientos y llamadas activas](procedimientos-almacenados.md)

## Cierre de las verificaciones STRIDE

La ejecución manual de `scripts/verify-stride-pending.py` sobre el mismo proyecto Compose y commit terminó con código 0, según el operador. El registro contiene **nueve resultados PASS para ocho controles**. T4 tiene dos resultados porque se ejecutó desde Productos y desde Órdenes. Estos resultados complementan los **92 casos automatizados únicos** del inventario anterior y los cuatro ensayos manuales D3. Las comprobaciones locales de T1, I1 y D2 respaldan esos mismos controles y no incrementan ninguno de los recuentos. [Registro manual](evidencias/validacion-integral/stride-pendientes.txt) · [Salida local](evidencias/validacion-integral/stride-local.txt) · [Procedimiento](verificacion-stride-pendiente.md)

| Control | Resultado observado |
| --- | --- |
| I1 | Listado con JWT CLIENTE denegado con 403. Perfil propio 200 sin campos privados. |
| D2 | `limit=100` aceptado. `limit=101` rechazado con 400 en Usuarios y 422 en Productos. |
| D4 | 51 líneas únicas y válidas rechazadas con 422 y `too_long` en `body.items`. |
| T3 | PATCH con `id` y `stock_reserved` rechazado con 422 y `extra_forbidden`. |
| T1 | El literal de prueba en filtros obtuvo 400/422/422. El identificador de login con apóstrofo obtuvo 401. Un filtro UUID válido obtuvo 200. |
| E3 | Acceso desde Productos directamente a Órdenes sin JWT rechazado con 401 y desafío `Bearer`. |
| T4 | Los clientes HTTPX internos obtuvieron 200 con nombres Docker válidos, rechazaron la IP fuera del SAN y rechazaron la configuración HTTP. Se confirmó que no siguen redirecciones. |
| E6 | Ambas operaciones se denegaron. La credencial técnica sola obtuvo 401 y con JWT CLIENTE obtuvo 403. El objetivo se verificó y el estado HTTP del primer caso difiere del escenario literal. |

**Cierre** de 36/36 controles implementados, 36/36 objetivos de seguridad verificados y 35/36 escenarios literales verificados. [Matriz definitiva](trazabilidad-stride-cwe.md)

## D3 y verificaciones manuales adicionales

| Evidencia | Pool | Adquisición al límite | HTTP al agotar | Recuperación |
| --- | --- | --- | --- | --- |
| [Usuarios](evidencias/validacion-integral/d3-users.txt) | 10 máximo | Conexión adicional rechazada tras 5,00 s | 503 | 200 y 0 pendientes |
| [Productos, pool](evidencias/validacion-integral/d3-products.txt) | 10 base + 5 adicionales | Conexión adicional rechazada tras 3,00 s | — | 0 ocupadas |
| [Productos, HTTP](evidencias/validacion-integral/d3-products-http.txt) | 15 ocupadas | — | 503 en 3,01 s | 200 y 0 ocupadas |
| [Órdenes](evidencias/validacion-integral/d3-orders.txt) | 10 base + 5 adicionales | Conexión adicional rechazada tras 3,00 s | 503 en 3,01 s | 200 y 0 ocupadas |

Las cuatro verificaciones dieron PASS. Se ejecutaron dentro de sus respectivos contenedores con instancias independientes de AppModule y DataSource en Usuarios, y SQLAlchemy y FastAPI TestClient en Productos y Órdenes. Se ocuparon todas las conexiones y se comprobó el límite mientras permanecían ocupadas. Eso satisface el máximo explícito, el timeout de adquisición y el 503 que exige D3. Se revisaron los valores `statement_timeout=5000` y `lock_timeout=2500` en los tres servicios sin agotar esos dos temporizadores. La prueba se limita a un pool por instancia. Quedan fuera la saturación del proceso principal por el Gateway y un ataque distribuido. La advertencia de obsolescencia de Starlette TestClient comunicada durante la ejecución se registra como mantenimiento. [Control D3](trazabilidad-stride-cwe.md)

## Incidencias de entorno y evidencias publicables

- Los intentos iniciales de consultar o iniciar Docker desde el sandbox recibieron acceso denegado al named pipe. La ejecución de PowerShell autorizada aportó los resultados de Compose. El cierre confirmó que el proceso del sandbox sigue sin acceso al motor.
- PowerShell etiquetó un mensaje escrito por `nginx -t` en stderr como `NativeCommandError`. La salida de Nginx validó el archivo de configuración. Schannel necesitó el ajuste de revocación de la CA local en PowerShell y devolvió `SEC_E_NO_CREDENTIALS` al repetirlo desde el sandbox. La verificación de cierre con Python sí finalizó correctamente.
- Pytest en el sandbox no pudo escribir en el directorio temporal de la cuenta Windows. Con un directorio temporal nuevo dentro del espacio autorizado, pasaron los nueve casos de la regresión local seleccionada. Los intentos de las unitarias Python de servicio que se detuvieron durante la importación se registran como incidencias de dependencias del ejecutor.
- Los diez archivos manuales coincidían byte a byte con las copias de la sesión PowerShell antes de preparar la publicación. En las copias publicables se neutralizaron rutas de perfil, el nombre del host del JUnit y problemas de codificación. Se conservaron resultados, tiempos, identificadores y estados. La CA pública local, los archivos de credenciales y las capturas completas de los procesos nativos se quedaron fuera del paquete.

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

## Regresión de integridad para la rúbrica

En el proyecto Compose aislado `secureshop-test-rubric-final`, la versión ajustada registró **16 unitarias de Órdenes aprobadas en 0,74 s** y **35 pruebas raíz aprobadas en 47,71 s**. La regresión raíz incluye compra, precios históricos, idempotencia, última unidad concurrente, recuperación tras fallo, restricciones SQL y estado final de operaciones rechazadas. Estos son resultados de una nueva ejecución que incluye casos de la línea base de 92.

Dos ejecuciones de `--seed-orders` devolvieron la misma orden `de2c7a7e-4dd5-44a8-9335-aa77b3afd975` en estado `CONFIRMADA` con total `17.83`.

En una base desechable se aplicó `004_order_intents` sobre `003_order_audit` con una solicitud pendiente, una fallida y una orden confirmada. Se verificaron las tres claves de idempotencia, una cabecera con un ítem y total `2.50`, y los cinco eventos de auditoría previos.

Ejecuta esta comprobación antes de integrar cambios en Órdenes. En PowerShell 5.1, desde la raíz, configura un proyecto de demostración aislado. La prueba de recuperación interrumpe servicios del proyecto indicado por `SECURESHOP_TEST_PROJECT`.

```powershell
$env:SECURESHOP_TEST_PROJECT = 'secureshop-test-integridad'
$env:SECURESHOP_TEST_STACK = '1'
$env:SECURESHOP_DEMO = '1'
$env:GATEWAY_BIND = '127.0.0.1'
$env:GATEWAY_PORT = '18098'
$env:SECURESHOP_TEST_URL = 'https://127.0.0.1:18098'
$env:SECURESHOP_CA_FILE = Join-Path $PWD '.secureshop-ca.crt'

docker compose -p $env:SECURESHOP_TEST_PROJECT up --build -d --wait
if ($LASTEXITCODE -ne 0) { throw 'Falló el despliegue de prueba' }
docker compose -p $env:SECURESHOP_TEST_PROJECT exec -T gateway cat /run/secureshop/ca/ca.crt |
    Set-Content -Encoding ascii $env:SECURESHOP_CA_FILE
docker compose -p $env:SECURESHOP_TEST_PROJECT run --rm --no-deps -T demo-verifier --seed-orders

$demoCredentials = (docker compose -p $env:SECURESHOP_TEST_PROJECT run --rm --no-deps -T demo-verifier --credentials |
    Out-String) | ConvertFrom-Json
$env:SECURESHOP_TEST_ADMIN = $demoCredentials.admin_username
$env:SECURESHOP_TEST_ADMIN_PASSWORD = $demoCredentials.admin_password
try {
    python -m pip install -r order-service-fast-api/requirements-test.txt
    if ($LASTEXITCODE -ne 0) { throw 'Falló la instalación de las dependencias de pruebas' }
    Push-Location order-service-fast-api
    try {
        python -m pytest -q tests
        if ($LASTEXITCODE -ne 0) { throw 'Fallaron las unitarias de Órdenes' }
    } finally {
        Pop-Location
    }
    python -m pytest -q tests/e2e/test_checkout.py tests/integration/test_compose_runtime.py tests/integration/test_compose_config.py tests/integration/test_order_policy.py
    if ($LASTEXITCODE -ne 0) { throw 'Falló la regresión de API y PostgreSQL' }
} finally {
    Remove-Item Env:SECURESHOP_TEST_ADMIN_PASSWORD -ErrorAction SilentlyContinue
    Remove-Variable demoCredentials -ErrorAction SilentlyContinue
}
```

El ensayo SQL directo ejecuta DML como `orders_app` y distingue las restricciones PK, FK, NOT NULL, CHECK y UNIQUE por el error concreto de PostgreSQL. También fuerza una violación después de insertar la cabecera y un ítem, comprueba que se revirtieron la cabecera, el ítem y la auditoría, y prueba que una cabecera sin ítems se rechaza al validar la restricción diferida. Las pruebas HTTP verifican el estado final ante falta de autorización, una cantidad inválida y un lote con producto inexistente. La prueba de reinicio observa cero filas de cabecera y detalle mientras el inventario está caído, y una fila de cada tipo tras recuperar el mismo UUID. [SQL directo](../tests/integration/sql/order-integrity.sql) · [Pruebas de integración](../tests/integration/test_compose_runtime.py)

## Verificacion independiente de seguridad

Responsable: Anabel Davila (JuDav-093).

Resultado: 25 pruebas aprobadas, 1 omitida y 0 fallidas
en 18.82 segundos.

Se corrigio la configuracion de OpenSSL en Windows
y el orden de ejecucion de las pruebas de saturacion.

[Evidencia de seguridad](evidencias/entrega-definitiva/anabel-seguridad.md)

# Cierre de las ocho verificaciones STRIDE

La línea base es el Word original, con SHA-256 `BD9B372183239A3BAAE07CB4226366A9D2B21FDB7ABFB9A8907AAEA2C09E721E`. El alcance de este procedimiento es la versión funcional `a022a44467c1fb0ed9df5c418a4d3c7f68f3a9dd` y el proyecto Compose aislado `secureshop-test-manual-20261209205456535`. [Planificación original](SecureShop_Matriz_STRIDE_VFinal.docx) · [Estado de la matriz](trazabilidad-stride-cwe.md)

El operador ejecutó el verificador en PowerShell y confirmó el código de salida 0. El registro contiene nueve PASS para ocho controles. T4 se comprobó desde Productos y desde Órdenes. E6 pasó el objetivo de denegación y conserva la diferencia de estado HTTP del escenario literal. [Registro definitivo](evidencias/validacion-integral/stride-pendientes.txt) · [Resultado en la matriz](trazabilidad-stride-cwe.md)

## Evidencia previa y criterios que se ejecutaron

| ID y CWE | Escenario según la planificación | Control implementado | Evidencia anterior al cierre | Comprobación ejecutada y criterio de aprobación |
| --- | --- | --- | --- | --- |
| I1 · CWE-862 | Usuarios devuelve datos personales a clientes sin autorización. La prueba prevista exige 403 al listar y perfil propio sin hash. | `UsersController.findAll` y `RolesGuard` reservan el listado a ADMIN y OPERADOR. `UsersService.getProfile` selecciona campos explícitos del propio usuario. | La prueba previa rechazó leer otro UUID y comprobó que el perfil omitía el hash. En este cierre se verificaron los metadatos de ambos métodos compilados. Falta el listado HTTP con JWT CLIENTE. | **Gateway.** Consultar `GET /api/v1/users` y `GET /api/v1/users/me` con el JWT de un CLIENTE. Exigir 403 sin datos del listado y 200 con nombre de usuario y correo coincidentes con su identidad. La respuesta del perfil debe excluir contraseña, hash y versión de sesión. |
| D2 · CWE-770 | Listados de productos o usuarios sin límite agotan recursos. Se prevé solicitar más de 100 registros. | `PaginationQueryDto`, `list_products_endpoint` y `OrderFilters` limitan los listados a 100 y validan los filtros. | Órdenes rechazó `limit=101` con 422. El DTO de Usuarios compilado aceptó 100 y rechazó 101 en ejecución local. Faltan los resultados HTTP de Usuarios y Productos. | **Gateway.** Usar ADMIN en `/api/v1/users` y CLIENTE en `/api/v1/products`. Con `limit=100`, ambos deben devolver 200 y como máximo 100 filas. Con `limit=101`, se esperan 400 en Usuarios y 422 en Productos. |
| T3 · CWE-915 | Una actualización de producto incluye atributos no permitidos. La prueba prevista envía atributos ajenos en PATCH. | `ProductUpdate` prohíbe campos extra y `update_product_endpoint` exige un rol de escritura. | La unidad Pydantic rechazó `stock_reserved`. El E2E rechazó un PATCH por RBAC. Falta confirmar el rechazo del esquema con un OPERADOR autenticado. | **Gateway.** Enviar a `PATCH /api/v1/products/{uuid}` un UUID de destino no utilizado y un cuerpo con `id` y `stock_reserved`. Exigir 422 con `extra_forbidden` para cada campo. Así se identifica el rechazo del DTO antes de que el destino pueda modificarse. |
| D4 · CWE-770 | Cuerpos y listas sobredimensionados consumen memoria y ancho de banda. Se esperan 413 para el cuerpo y 422 para una lista mayor al límite. | Nginx limita el tamaño de la solicitud. `OrderCreate.items` admite hasta 50 líneas y cada línea tiene UUID y cantidad validados. | El E2E ya obtuvo 413 y otros 422 por listas vacías o duplicadas. Falta el rechazo por longitud de una lista bien formada. | **Gateway.** Enviar a `POST /api/v1/orders` 51 UUID distintos, cantidades `1`, JWT CLIENTE y una clave de idempotencia nueva. Exigir 422 con el error `too_long` en `body.items`. Los UUID de prueba quedan fuera del catálogo existente. |
| T1 · CWE-89 | Usuarios construye consultas de registro o lectura sin parámetros. La planificación extiende la protección a ORM y CALL en los tres servicios. | `UsersService.findForAuthentication`, `findActiveWithRoles`, la capa de catálogo y `repository.list_orders` usan binds o expresiones del ORM. Los procedimientos contienen SQL estático y los ordenamientos son fijos. | Las unidades y los CALL verificaron parámetros y literales con comillas. Antes se probó una contraseña inválida con comilla. En este cierre se comprobó el rechazo del literal en el DTO de Usuarios y que el método de login entrega el identificador por separado al QueryBuilder. Falta observar el tratamiento HTTP de los filtros e identificador de login. | **Gateway.** Usar el literal inocuo `O'Connor` como `limit` en Usuarios y Productos y como `user_id` en Órdenes. Exigir 400, 422 y 422. En login, un identificador inexistente con apóstrofo debe producir 401. Un UUID válido del cliente de prueba debe devolver 200 y una lista vacía en Órdenes. Se combina con la evidencia anterior del enlace al driver. |
| E3 · CWE-306 | Un cliente accede a un servicio que delega toda autenticación en el Gateway. La prueba exige 401 por acceso directo sin token. | Compose publica solo Nginx. `order_user` aplica `HTTPBearer` localmente y el Gateway excluye las rutas técnicas. | El único puerto publicado y el 404 de rutas internas tienen evidencia. Productos ya rechazó el acceso directo sin JWT. Falta la negativa directa de Órdenes desde una red del proyecto. | **Dentro de Productos.** Consultar `https://orders:8001/api/v1/orders/me` por la red `products-orders`, con CA válida y sin JWT. Exigir 401 y `WWW-Authenticate: Bearer`. |
| E6 · CWE-863 | Una identidad técnica comprometida intenta operar fuera de sus permisos. La prueba prevista pide 403 al editar precio o asignar rol con credencial de Órdenes. | `require_scope` protege las operaciones internas. En las rutas de usuario el JWT y el rol se verifican por separado. La credencial técnica se envía en `X-Service-Credential`. | Los scopes incorrectos obtuvieron 403 y la credencial sola obtuvo 401 en otras rutas públicas. Faltaban las rutas concretas de precio y asignación de rol. | **Dentro de Órdenes.** Usar los secretos técnicos montados para `PATCH /api/v1/products/{uuid}` y `POST /api/v1/user-roles`, con UUID no utilizados. Ambas rutas devolvieron 401 con credencial sola y 403 si además se presentaba un JWT CLIENTE. La denegación cumple el objetivo y el 401 queda registrado como desviación literal. |
| T4 · CWE-319 | Un canal REST interno sin protección permite alterar los datos del pedido. El cliente interno debe rechazar un certificado inválido y HTTP. | Los `lifespan` de Productos y Órdenes configuran HTTPX con la CA local y verificación de nombre. `Settings` exige HTTPS y los clientes no siguen redirecciones. La credencial técnica viaja en cabecera propia. | La compra usó TLS. Hubo pruebas negativas en el Gateway y en un cliente de prueba, sin observar el rechazo de los clientes HTTPX que construyen los servicios. | **Dentro de Productos y Órdenes.** Instanciar los clientes reales en un proceso de comprobación, sin ejecutar sus trabajadores de inventario. Exigir 200 hacia el nombre Docker legítimo y error `CERTIFICATE_VERIFY_FAILED` por nombre al usar la IP Docker fuera del SAN. Verificar además que la configuración rechaza URLs HTTP y que los clientes no siguen redirecciones. Se cubren Productos → Usuarios y Órdenes → Usuarios/Productos. |

Los ensayos de filtros usan un literal y tipos inválidos para probar el tratamiento de datos. El cierre de T1 conserva como evidencia complementaria el código de enlace y la ejecución anterior de los procedimientos. [Pruebas registradas](pruebas.md)

Antes de la ejecución manual se compiló Usuarios y se ejecutaron tres comprobaciones con las clases reales. Pasaron la validación de límites y del literal en el DTO, la verificación de roles publicados por los decoradores de Nest y el enlace separado del identificador de login al QueryBuilder. El sandbox siguió sin acceso al named pipe de Docker. Estas comprobaciones locales respaldan el cierre manual de los mismos controles. [Salida local](evidencias/validacion-integral/stride-local.txt)

## Ejecución conjunta en PowerShell 5.1

Ejecuta este bloque desde la raíz de trabajo que contiene `scripts\verify-stride-pending.py`. Las variables de la sesión anterior indican el clon limpio y el entorno ya levantado. El verificador compara el commit y el estado del checkout, exige el nombre de proyecto y puerto validados y toma la CA pública de la sesión. Requiere únicamente la biblioteca estándar del Python existente. [Verificador](../scripts/verify-stride-pending.py)

```powershell
$verifier = (Resolve-Path -LiteralPath '.\scripts\verify-stride-pending.py').Path
$report = Join-Path $evidence 'stride-pendientes.txt'
$env:PYTHONIOENCODING = 'utf-8'
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
& $python $verifier `
    --project $project `
    --checkout $checkout `
    --gateway $env:SECURESHOP_TEST_URL `
    --ca $env:SECURESHOP_CA_FILE | Tee-Object -FilePath $report
$result = $LASTEXITCODE
if ($result -ne 0) { throw "Verificación incompleta (código $result). Evidencia en $report" }
```

Si se abrió una nueva sesión de PowerShell, recupera las variables desde el directorio de evidencia de la ejecución manual antes del bloque anterior.

```powershell
$project = 'secureshop-test-manual-20261209205456535'
$evidence = Join-Path $env:TEMP $project
$checkout = Join-Path $evidence 'checkout'
$python = Join-Path $evidence 'pytest-venv\Scripts\python.exe'
$env:SECURESHOP_TEST_URL = 'https://127.0.0.1:18095'
$env:SECURESHOP_CA_FILE = Join-Path $evidence 'ca.crt'
```

El verificador crea una sola cuenta ficticia para obtener un JWT CLIENTE auténtico. Usa identificadores no utilizados para solicitudes negativas que podrían modificar datos. Los secretos demo se capturan en memoria, la credencial técnica permanece dentro del contenedor y el JWT CLIENTE se entrega al proceso de prueba por stdin. El resultado solo imprime estados y mensajes de comprobación. T4 inicia clientes HTTPX en procesos separados y deja inactivos sus trabajadores de inventario. Los procesos principales del despliegue permanecen levantados.

Revisa los `PASS` de ambos clientes de T4 y la nota de E6 en cada repetición. Un código 0 incluye el rechazo 401 con credencial técnica sola. Se conserva esa respuesta en el contrato y se registra aparte el 403 previsto literalmente en el Word. [Decisión E6](trazabilidad-stride-cwe.md#desviación-documentada-de-e6)

## Secuencia de persistencia en la revisión histórica

Los resultados de esta sección corresponden a la revisión anterior al ajuste de la rúbrica. La revisión actual escribe la cabecera y los ítems en la misma transacción tras validar la reserva y usa `order_intents` para recuperar intentos previos. [Procedimiento actual](procedimientos-almacenados.md#cabecera-y-detalle-de-orden) · [Regresión de integridad](pruebas.md#regresión-de-integridad-para-la-rúbrica)

Los apartados 7 y 8 sitúan la validación de productos antes de persistir cabecera y detalle. El código autentica al usuario y valida el esquema, persiste una cabecera `PENDIENTE` con clave idempotente, y usa su UUID como identificador de la reserva. Cuando Productos valida y reserva el lote, Órdenes persiste en una segunda transacción el detalle con precios autorizados y el total. Solo persiste `CONFIRMADA` tras observar `CONFIRMADA` en la reserva de Productos. [API de Órdenes](../order-service-fast-api/app/api.py) · [Coordinador](../order-service-fast-api/app/coordinator.py) · [Procedimiento de Órdenes](procedimientos-almacenados.md)

La cabecera temprana es una desviación literal del orden planificado. Cumple la regla funcional de validación previa a la persistencia del detalle comercial y a la confirmación. Conserva las garantías verificadas de precio, no sobreventa, auditoría y recuperación que corresponden a T2, T6, R1 y D5. Añade una ventana de consistencia eventual. Por ejemplo, una reserva puede estar confirmada mientras la cabecera aún figura `PENDIENTE` tras una caída entre bases. Puede quedar una cabecera `FALLIDA` para una reserva rechazada. Las escrituras locales conservan la clave de idempotencia y el historial de estados. [Arquitectura de consistencia](arquitectura.md)

El reconciliador usa registros pendientes persistidos, fechas de reintento y el mismo UUID para consultar o compensar una reserva. Un timeout de confirmación se contrasta con el estado remoto. La unidad verificó timeout ambiguo y compensación, y el E2E probó caída de Productos, reinicio de Órdenes y recuperación de la misma orden. La convergencia depende de que vuelvan los servicios y sus datos. La pérdida de una base o restauraciones desalineadas requieren conciliación operativa. [Evidencia de la suite integral](evidencias/validacion-integral/pytest.xml)

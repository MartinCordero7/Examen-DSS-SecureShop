# Cierre de la entrega académica

La implementación del backend está preparada para entrega. Finalizaron la validación integral desde un clon Git local, la compra de demostración y los ensayos de cierre. Se verificaron **36/36 controles implementados (100 %)**, **36/36 objetivos de seguridad (100 %)** y **35/36 escenarios literales (97,2 %)**. E6 cumple el objetivo y conserva una desviación literal de estado HTTP. [Matriz y evidencia por control](trazabilidad-stride-cwe.md)

## Requisitos comprobados

| Requisito | Evidencia y alcance |
| --- | --- |
| Tres microservicios, tres PostgreSQL independientes y Gateway Nginx | Siete componentes saludables. Solo Gateway publicado, en `127.0.0.1:18095` durante la prueba. Tres conexiones propias a PostgreSQL permitidas y seis cruzadas bloqueadas. |
| Consultas parametrizadas y procedimientos activos | Se revisaron los binds de TypeORM y SQLAlchemy, se ejecutaron las cuatro firmas SQL versionadas bajo los roles runtime y el cierre de T1 comprobó filtros y login por HTTP. |
| Existencia y rol vigente del usuario | Los caminos de autenticación usan `sp_validar_usuario` en `users_db`. Los casos HTTP rechazaron usuarios desconocidos e inactivos. El checkout de dos productos rechazó al cliente cuyo rol se retiró y funcionó después de restaurarlo. |
| Validación de cada producto y reserva | El lote con un UUID inválido se rechazó sin consumo parcial. Casos independientes rechazaron productos inexistentes, inactivos, eliminados o sin stock. Dos pedidos concurrentes por la última unidad obtuvieron 201 y 409. |
| Roles, alta y permisos | ADMIN creó un nuevo usuario y el servidor aplicó CLIENTE. OPERADOR preparó el catálogo. CLIENTE listó productos activos y solo accedió a órdenes propias. Los casos de roles y scopes comprobaron 401, 403 y 404 según el punto de rechazo. |
| Mínimo privilegio entre servicios | Se exigió identidad técnica en rutas internas, se rechazaron scopes incorrectos y se verificaron privilegios PostgreSQL y conectividad por red. E3 obtuvo 401 en el acceso directo sin JWT. E6 verificó la denegación de edición de precio y asignación de rol. |
| Compra completa y persistencia | Orden `1c7be771-9641-49df-9d1a-6ecd0c3d1732`, dos detalles, total `13.83`, estado `CONFIRMADA`. La cuenta de aplicación obtuvo la misma fila con TLS antes y después del reinicio de `orders_db`. |
| Inicialización y replicabilidad | Un clon Git local limpio de `a022a44467c1fb0ed9df5c418a4d3c7f68f3a9dd` arrancó con volúmenes nuevos y sin `.env`. Los siete servicios auxiliares terminaron con código 0. |
| Pruebas y trazabilidad | 92 casos automatizados únicos aprobados entre las ejecuciones documentadas. La suite Docker ejecutó 54 y omitió solo el de identidad directa de Usuarios, respaldado por la ejecución nativa. Por separado, los cuatro ensayos D3 y las nueve verificaciones de cierre dieron PASS. |

Evidencia de ejecución y alcance por caso. [Contenedores](evidencias/validacion-integral/contenedores.txt) · [Pruebas](pruebas.md) · [Compra](evidencias/validacion-integral/demostracion.txt) · [Persistencia](evidencias/validacion-integral/persistencia.txt)

## Decisiones arquitectónicas y riesgos residuales

- **Cabecera `PENDIENTE`.** Los apartados 7 y 8 del Word sitúan la validación de referencias externas antes de persistir la orden. Se conserva la cabecera temprana después de validar al usuario y antes de llamar a Productos. Hace durables la clave de idempotencia y el UUID de la reserva para reconciliar interrupciones. Los productos se validan antes de escribir detalles, precios y total. Órdenes solo confirma tras observar la confirmación del inventario. Se acepta una ventana de consistencia eventual en la que el inventario puede aparecer confirmado mientras la orden sigue pendiente. La convergencia requiere recuperar ambos servicios y sus datos. Una restauración desalineada requiere conciliación antes de reabrir escrituras. [Flujo y procedimientos](procedimientos-almacenados.md)
- **E6.** Se conserva 401 ante una credencial técnica sin JWT de usuario y 403 cuando el JWT pertenece a un CLIENTE sin privilegios. El verificador observó ambos estados al editar precio y al asignar rol. La denegación satisface el objetivo de seguridad. El 401 del primer caso difiere del 403 literal y se registra como una desviación del contrato planificado. [Contratos HTTP](api.md) · [E6 en la matriz](trazabilidad-stride-cwe.md#desviación-documentada-de-e6)
- La validación cubre la configuración académica local. La administración del host, la rotación de secretos, la revocación de certificados, la integridad del reloj y el abuso distribuido conservan riesgos operativos. La prueba D3 verificó el límite y la recuperación por instancia. [Informe de seguridad](seguridad.md)

El SHA-256 del Word coincide con la copia validada. Su valor es `BD9B372183239A3BAAE07CB4226366A9D2B21FDB7ABFB9A8907AAEA2C09E721E`. [Planificación original](SecureShop_Matriz_STRIDE_VFinal.docx)

## Contenido preparado y estado Git

La raíz de trabajo integra dos repositorios de origen. El candidato local agrupa **228 archivos** en un solo índice Git. Frente al commit validado, modifica siete archivos de documentación e higiene Git y añade diecinueve archivos, entre ellos los informes, el verificador y dieciséis evidencias. El código funcional coincide con el commit validado. El único commit alcanzable del candidato es la instantánea raíz `a022a44467c1fb0ed9df5c418a4d3c7f68f3a9dd`. Los historiales de los repositorios de origen quedaron fuera del candidato. Se revisaron la instantánea raíz y el índice final en busca de secretos y archivos locales. El índice excluye configuraciones de entorno reales, certificados y llaves locales, credenciales generadas, cachés, dependencias instaladas y datos de PostgreSQL.

El destino es `https://github.com/MartinCordero7/Secure-Shop.git`. La replicabilidad se comprobó desde un clon Git local. La consulta de referencias de GitHub falló por la conectividad del sandbox. La comprobación en PowerShell precede al commit y al envío para preservar cualquier referencia remota que ya exista.

## Publicación desde PowerShell 5.1

Ejecuta este bloque desde la raíz de trabajo después de autorizar la publicación. Está preparado para un remoto vacío y un índice con los 228 archivos auditados. Si GitHub ya tiene referencias, el bloque se detiene antes del commit y del envío para que se pueda revisar el historial remoto.

```powershell
$repo = (Resolve-Path -LiteralPath '.\.secureshop-cache\stride\entrega-final-secure-shop').Path.Replace('\', '/')
$remote = 'https://github.com/MartinCordero7/Secure-Shop.git'
$base = 'a022a44467c1fb0ed9df5c418a4d3c7f68f3a9dd'
$expectedTree = (Get-Content -Raw -LiteralPath '.\.secureshop-cache\stride\arbol-publicacion.txt').Trim()

function Invoke-SecureShopGit {
    git -c "safe.directory=$repo" -C $repo @args
    if ($LASTEXITCODE -ne 0) { throw "Falló git $($args[0]) (código $LASTEXITCODE)" }
}

if ((Invoke-SecureShopGit remote get-url --push origin) -ne $remote) { throw 'Destino inesperado' }
if ((Invoke-SecureShopGit rev-parse HEAD) -ne $base) { throw 'Base local inesperada' }
if ((Invoke-SecureShopGit symbolic-ref --short HEAD) -ne 'main') { throw 'Rama local inesperada' }
$lineage = @(Invoke-SecureShopGit rev-list --parents --all)
if ($lineage.Count -ne 1 -or $lineage[0] -ne $base) { throw 'El historial local cambió' }
if (@(Invoke-SecureShopGit ls-files).Count -ne 228) { throw 'El índice no coincide con la entrega' }
if (@(Invoke-SecureShopGit diff --cached --name-only).Count -ne 26) { throw 'Cambios preparados inesperados' }
Invoke-SecureShopGit diff --quiet
Invoke-SecureShopGit diff --cached --check
if ((Invoke-SecureShopGit write-tree) -ne $expectedTree) { throw 'El árbol cambió después de la auditoría' }

$refs = @(Invoke-SecureShopGit ls-remote --symref origin)
if ($refs.Count -gt 0) {
    $refs
    throw 'GitHub ya contiene referencias. Revisa el historial remoto antes de integrar.'
}

Invoke-SecureShopGit commit -m 'docs: consolidate SecureShop validation and delivery'
$newCommit = Invoke-SecureShopGit rev-parse HEAD
if ((Invoke-SecureShopGit rev-parse 'HEAD^{tree}') -ne $expectedTree -or
    (Invoke-SecureShopGit rev-list --parents -n 1 HEAD) -ne "$newCommit $base") {
    throw 'El commit no coincide con el árbol y la base auditados'
}
Invoke-SecureShopGit push --no-follow-tags --set-upstream origin 'refs/heads/main:refs/heads/main'
$published = @(Invoke-SecureShopGit ls-remote --symref origin HEAD 'refs/heads/main')
$published
if ($published -notcontains "ref: refs/heads/main`tHEAD" -or $published -notcontains "$newCommit`trefs/heads/main") {
    throw 'El remoto no confirmó main como rama predeterminada con el commit esperado'
}
```

Al verificar la salida final, `HEAD` debe apuntar a `refs/heads/main` y su hash debe coincidir con `git -C $repo rev-parse HEAD`. El bloque envía solo `main`, sin etiquetas y sin forzar referencias. [Comandos de instalación](../README.md#arranque-desde-git)

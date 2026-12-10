param(
    [Parameter(Mandatory = $true)][string]$Ruta,
    [ValidateSet('Integridad', 'Seguridad', 'Completo')][string]$Perfil = 'Completo',
    [ValidateRange(1024, 65535)][int]$Puerto = 18109,
    [string]$Python = 'python.exe'
)

$ErrorActionPreference = 'Stop'
$repo = (Resolve-Path -LiteralPath $Ruta).Path
$compose = Join-Path $repo 'compose.yaml'
$envFile = Join-Path $repo '.env.example'
if (!(Test-Path -LiteralPath $compose) -or !(Test-Path -LiteralPath $envFile)) { throw 'Indica la raiz de SecureShop.' }
& $Python -m pytest --version
if ($LASTEXITCODE -ne 0) { throw 'Instala pytest en el Python indicado antes de ejecutar.' }

$runId = [Guid]::NewGuid().ToString('N').Substring(0, 8)
$project = "secureshop-test-examen-$runId"
$override = Join-Path ([IO.Path]::GetTempPath()) "$project.yaml"
$ca = Join-Path ([IO.Path]::GetTempPath()) "$project.crt"
$services = @(
    'services:'
    "  users: {image: 'secureshop-check/users:$runId'}"
    "  users-migrate: {image: 'secureshop-check/users:$runId'}"
    "  users-demo: {image: 'secureshop-check/users:$runId'}"
    "  products: {image: 'secureshop-check/products:$runId'}"
    "  products-migrate: {image: 'secureshop-check/products:$runId'}"
    "  products-demo: {image: 'secureshop-check/products:$runId'}"
    "  orders: {image: 'secureshop-check/orders:$runId'}"
    "  orders-migrate: {image: 'secureshop-check/orders:$runId'}"
)
Set-Content -LiteralPath $override -Encoding ascii -Value $services
$settings = @{
    COMPOSE_FILE = "$compose;$override"
    GATEWAY_BIND = '127.0.0.1'
    GATEWAY_PORT = [string]$Puerto
    SECURESHOP_DEMO = '1'
    SECURESHOP_TEST_STACK = '1'
    SECURESHOP_TEST_PROJECT = $project
    SECURESHOP_TEST_ENV_FILE = $envFile
    SECURESHOP_TEST_URL = "https://127.0.0.1:$Puerto"
    SECURESHOP_CA_FILE = $ca
    SECURESHOP_TEST_DIRECT_IDENTITY = $null
    SECURESHOP_TEST_JWT_SECRET = $null
    SECURESHOP_TEST_ADMIN = $null
    SECURESHOP_TEST_ADMIN_PASSWORD = $null
}
$previous = @{}
foreach ($name in $settings.Keys) {
    $previous[$name] = [Environment]::GetEnvironmentVariable($name, 'Process')
    [Environment]::SetEnvironmentVariable($name, $settings[$name], 'Process')
}

function Invoke-ComposeCheck {
    docker compose --env-file $envFile -p $project @args
    if ($LASTEXITCODE -ne 0) { throw "docker compose $($args[0]) fallo ($LASTEXITCODE)." }
}

$started = $false
Push-Location -LiteralPath $repo
try {
    Write-Output "Proyecto aislado: $project"
    git rev-parse HEAD
    if ($LASTEXITCODE -ne 0) { throw 'La ruta debe ser una clonacion Git del proyecto.' }
    Invoke-ComposeCheck config --quiet
    Invoke-ComposeCheck build tls-init users products orders gateway
    $started = $true
    Invoke-ComposeCheck up -d --no-build --wait --wait-timeout 150
    Invoke-ComposeCheck ps --status running
    Invoke-ComposeCheck exec -T gateway cat /run/secureshop/ca/ca.crt | Set-Content -LiteralPath $ca -Encoding ascii

    if ($Perfil -ne 'Seguridad') {
        $seed = Invoke-ComposeCheck run --rm --no-deps -T demo-verifier --seed-orders
        $repeat = Invoke-ComposeCheck run --rm --no-deps -T demo-verifier --seed-orders
        if ($seed -ne $repeat -or $seed -notmatch 'CONFIRMADA, total 17\.83') { throw 'La semilla no fue idempotente.' }
        Write-Output $seed
        Write-Output 'La segunda ejecucion reutilizo la misma orden.'
    }

    $demo = (Invoke-ComposeCheck run --rm --no-deps -T demo-verifier --credentials | Out-String) | ConvertFrom-Json
    $env:SECURESHOP_TEST_ADMIN = $demo.admin_username
    $env:SECURESHOP_TEST_ADMIN_PASSWORD = $demo.admin_password
    if ($Perfil -ne 'Integridad') {
        $env:SECURESHOP_TEST_JWT_SECRET = Invoke-ComposeCheck exec -T users cat /run/secureshop/jwt/JWT_SECRET
    }
    $tests = switch ($Perfil) {
        'Integridad' { @('tests/e2e/test_checkout.py', 'tests/integration/test_compose_runtime.py', 'tests/integration/test_compose_config.py', 'tests/integration/test_order_policy.py') }
        'Seguridad' { @('tests/security', 'tests/e2e/test_users_http.py', 'tests/integration/test_compose_runtime.py::test_technical_credentials_and_scopes', 'tests/integration/test_compose_runtime.py::test_audit_persists_changes_attributed_to_two_operators_and_correlates_order') }
        'Completo' { @('tests') }
    }
    & $Python -m pytest -q -rs -p no:cacheprovider $tests
    if ($LASTEXITCODE -ne 0) { throw 'La regresion no aprobo.' }
} finally {
    try {
        if ($started) { Invoke-ComposeCheck down --volumes }
    } finally {
        Pop-Location
        foreach ($name in $previous.Keys) {
            [Environment]::SetEnvironmentVariable($name, $previous[$name], 'Process')
        }
        Remove-Item -LiteralPath $override, $ca -ErrorAction SilentlyContinue
    }
}

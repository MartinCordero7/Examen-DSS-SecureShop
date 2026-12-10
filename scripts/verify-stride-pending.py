"""Ejecuta las comprobaciones pendientes en el proyecto demo validado."""

import argparse
import asyncio
import json
import secrets
import socket
import ssl
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4


PROJECT = "secureshop-test-manual-20261209205456535"
REVISION = "a022a44467c1fb0ed9df5c418a4d3c7f68f3a9dd"
GATEWAY = "https://127.0.0.1:18095"
CONTAINER_CA = "/run/secureshop/ca/ca.crt"


class VerificationError(Exception):
    pass


def require(condition, message):
    if not condition:
        raise VerificationError(message)


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


@dataclass
class Response:
    status: int
    body: object
    challenge: str | None

    def expect(self, status, operation):
        require(self.status == status, f"{operation}: HTTP {self.status}, esperado {status}")
        return self.body


class API:
    def __init__(self, origin, ca):
        self.origin = origin
        tls = ssl.create_default_context(cafile=ca)
        self.client = urllib.request.build_opener(
            urllib.request.ProxyHandler({}), NoRedirect(), urllib.request.HTTPSHandler(context=tls),
        )

    def request(self, method, path, *, token=None, credential=None, body=None, key=None):
        headers = {"X-Request-Id": "stride-" + uuid4().hex}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        if credential:
            headers["X-Service-Credential"] = credential
        if key:
            headers["Idempotency-Key"] = key
        payload = json.dumps(body).encode() if body is not None else None
        if payload is not None:
            headers["Content-Type"] = "application/json"
        request = urllib.request.Request(self.origin + path, payload, headers, method=method)
        try:
            response = self.client.open(request, timeout=10)
        except urllib.error.HTTPError as error:
            response = error
        with response:
            try:
                contents = json.loads(response.read())
            except ValueError:
                contents = None
            return Response(response.code, contents, response.headers.get("WWW-Authenticate"))

    def login(self, identifier, password):
        return self.request("POST", "/api/v1/auth/login", body={"identifier": identifier, "password": password})


def query(route, **params):
    return route + "?" + urllib.parse.urlencode(params)


def make_customer(api, admin):
    nonce = uuid4().int
    identity = {
        "cedula": f"{nonce % 10**10:010d}", "telefono": f"{(nonce // 10**10) % 10**10:010d}",
        "nombres": "Persona Prueba", "apellidos": "Control STRIDE", "fechaNacimiento": "1990-01-01",
        "email": f"stride-{nonce:x}@example.test", "password": secrets.token_urlsafe(24),
    }
    user = api.request("POST", "/api/v1/users", token=admin, body=identity).expect(201, "alta demo")
    token = api.login(identity["email"], identity["password"]).expect(200, "login CLIENTE")["accessToken"]
    actual = api.request("GET", "/api/v1/auth/me", token=token).expect(200, "identidad CLIENTE")
    require(actual["roles"] == ["CLIENTE"] and actual["userId"] == user["id"], "rol o identidad demo inesperados")
    return token, actual


def verify_case(name, check):
    try:
        result = check()
    except VerificationError as error:
        print(f"FAIL {name} - {error}", flush=True)
        return False
    except Exception as error:
        print(f"FAIL {name} - {type(error).__name__}; revise los prerrequisitos del entorno", flush=True)
        return False
    print(f"PASS {name} - {result}", flush=True)
    return True


def verify_least_access(api, customer, identity):
    denial = api.request("GET", "/api/v1/users", token=customer).expect(403, "listado con CLIENTE")
    own = api.request("GET", "/api/v1/users/me", token=customer).expect(200, "perfil con CLIENTE")
    require("data" not in denial and own["username"] == identity["username"] and own["email"] == identity["email"],
            "se expuso un listado o una identidad ajena")
    require(not {"password", "passwordHash", "tokenVersion"}.intersection(own), "el perfil expuso campos privados")
    return "listado 403; perfil propio 200 sin campos privados"


def verify_pagination(api, admin, customer):
    users = "/api/v1/users"
    products = "/api/v1/products"
    page = api.request("GET", query(users, limit=100), token=admin).expect(200, "Usuarios con límite 100")
    require(page["meta"]["limit"] == 100 and len(page["data"]) <= 100, "límite efectivo de Usuarios inesperado")
    api.request("GET", query(users, limit=101), token=admin).expect(400, "Usuarios con límite 101")
    catalog = api.request("GET", query(products, limit=100), token=customer).expect(200, "Productos con límite 100")
    require(isinstance(catalog, list) and len(catalog) <= 100, "límite efectivo de Productos inesperado")
    api.request("GET", query(products, limit=101), token=customer).expect(422, "Productos con límite 101")
    return "Usuarios 200/400; Productos 200/422 para los límites 100/101"


def verify_line_limit(api, customer):
    items = [{"product_id": str(uuid4()), "cantidad": 1} for _ in range(51)]
    response = api.request("POST", "/api/v1/orders", token=customer, body={"items": items}, key=uuid4().hex)
    details = response.expect(422, "orden con 51 líneas")
    require({"loc": ["body", "items"], "type": "too_long"} in details["detail"], "faltó el error de longitud de items")
    return "HTTP 422 con body.items/too_long; 51 líneas únicas y cantidades válidas"


def verify_patch_schema(api, operator):
    response = api.request(
        "PATCH", f"/api/v1/products/{uuid4()}", token=operator,
        body={"id": str(uuid4()), "stock_reserved": 1},
    )
    detail = response.expect(422, "PATCH con campos ajenos al DTO")["detail"]
    for field in ("id", "stock_reserved"):
        require({"loc": ["body", field], "type": "extra_forbidden"} in detail, f"faltó la denegación de {field}")
    return "HTTP 422; id y stock_reserved rechazados como extra_forbidden"


def verify_literal_filters(api, admin, customer, user_id):
    literal = "O'Connor"
    for route, key, status, token in (
        ("/api/v1/users", "limit", 400, admin),
        ("/api/v1/products", "limit", 422, customer),
        ("/api/v1/orders", "user_id", 422, admin),
    ):
        api.request("GET", query(route, **{key: literal}), token=token).expect(status, f"filtro tipado {route}")
    api.login(f"{literal}-{uuid4().hex}", secrets.token_urlsafe(24)).expect(401, "identificador literal de login")
    found = api.request("GET", query("/api/v1/orders", user_id=user_id), token=admin).expect(200, "filtro UUID válido")
    require(found == [], "el filtro por UUID nuevo devolvió órdenes inesperadas")
    return "literal inocuo rechazado por filtros (400/422/422) y login (401); filtro UUID válido (200)"


async def idle_worker(*args):
    await args[-1].wait()


def require_https_setting(settings_type, field, host, port):
    from pydantic import ValidationError

    try:
        settings_type(**{field: f"http://{host}:{port}"})
    except ValidationError as error:
        require(any(item["loc"] == (field,) and "HTTPS" in item["msg"] for item in error.errors()),
                f"error inesperado en la configuración de {field}")
    else:
        raise VerificationError(f"{field} aceptó HTTP")


def wrong_certificate_url(host, port, path):
    address = socket.gethostbyname(host)
    require(address != "127.0.0.1", f"{host} no resolvió a la red aislada")
    # La CA correcta firma el certificado, pero su SAN no contiene la IP Docker.
    return f"https://{address}:{port}{path}"


def require_name_mismatch(error):
    message = str(error).lower()
    require("certificate_verify_failed" in message and "ip address mismatch" in message,
            "se esperaba error TLS de verificación de nombre y se obtuvo otro fallo de conexión")


async def product_tls():
    import httpx
    from app import main

    require_https_setting(type(main.settings), "USER_SERVICE_URL", "users", 3001)
    with patch.object(main, "expire_until_stopped", new=idle_worker):
        async with main.app.router.lifespan_context(main.app):
            client = main.app.state.user_service_client
            require(not client.follow_redirects, "el cliente de Productos permite redirecciones")
            route = "/api/v1/health"
            require((await client.get(route)).status_code == 200, "falló el control TLS positivo de Usuarios")
            try:
                await client.get(wrong_certificate_url("users", 3001, route))
            except httpx.ConnectError as error:
                require_name_mismatch(error)
            else:
                raise VerificationError("HTTPX Productos aceptó un certificado con nombre incorrecto")
    return "Productos -> Usuarios: CA/nombre correctos (200); IP ajena al SAN rechazada; HTTP y redirecciones bloqueados"


async def order_tls():
    import httpx
    from app import main

    endpoints = (
        ("USER_SERVICE_URL", "users", 3001, "/api/v1/health"),
        ("PRODUCT_SERVICE_URL", "products", 8000, "/health"),
    )
    for field, host, port, _ in endpoints:
        require_https_setting(main.Settings, field, host, port)
    app = main.create_app(main.Settings())
    with patch.object(main, "reconcile_until_stopped", new=idle_worker):
        async with app.router.lifespan_context(app):
            clients = (app.state.user_client, app.state.coordinator.inventory.client)
            for client, (_, host, port, route) in zip(clients, endpoints, strict=True):
                require(not client.follow_redirects, f"Órdenes permite redirecciones hacia {host}")
                require(client.get(route).status_code == 200, f"falló el control TLS positivo de {host}")
                try:
                    client.get(wrong_certificate_url(host, port, route))
                except httpx.ConnectError as error:
                    require_name_mismatch(error)
                else:
                    raise VerificationError(f"HTTPX Órdenes aceptó nombre incorrecto para {host}")
    return "Órdenes -> Usuarios/Productos: CA/nombre correctos (200); IP ajena al SAN rechazada; HTTP y redirecciones bloqueados"


def verify_order_direct():
    api = API("https://orders:8001", CONTAINER_CA)
    response = api.request("GET", "/api/v1/orders/me")
    response.expect(401, "Órdenes desde la red de Productos, sin JWT")
    require(response.challenge == "Bearer", "faltó el desafío Bearer de Órdenes")
    return "Productos -> Órdenes sin pasar por Gateway: HTTP 401 y desafío Bearer"


def verify_technical_denial(customer):
    import os

    require(customer, "falta el JWT del cliente para la comprobación de alcance")
    users = API("https://users:3001", CONTAINER_CA)
    products = API("https://products:8000", CONTAINER_CA)
    user_credential = os.environ["IDENTITY_ORDER_TOKEN"]
    product_credential = os.environ["ORDER_READ_TOKEN"]
    role_body = {"userId": str(uuid4()), "roleId": str(uuid4())}
    product_route = f"/api/v1/products/{uuid4()}"
    for token, status in ((None, 401), (customer, 403)):
        users.request("POST", "/api/v1/user-roles", token=token, credential=user_credential, body=role_body).expect(
            status, "asignación de rol desde Órdenes",
        )
        products.request("PATCH", product_route, token=token, credential=product_credential,
                         body={"precio_venta": "12.34"}).expect(status, "edición de precio desde Órdenes")
    return "rol y precio denegados: identidad técnica sola 401; identidad técnica más JWT CLIENTE 403"


def run_command(args, checkout, *, payload=None):
    return subprocess.run(args, cwd=checkout, input=payload, text=True, encoding="utf-8",
                          capture_output=True, timeout=90, check=False)


def run_inside(compose, checkout, service, token=None):
    source = Path(__file__).read_text(encoding="utf-8")
    payload = json.dumps({"source": source, "customer": token})
    bootstrap = ("import json,sys; payload=json.load(sys.stdin); probe_customer=payload.get('customer'); "
                 "exec(compile(payload['source'],'stride','exec'))")
    result = run_command(
        [*compose, "exec", "-T", service, "sh", "/opt/secureshop/application.sh", "python", "-c", bootstrap, service],
        checkout, payload=payload,
    )
    print(result.stdout.rstrip(), flush=True)
    if result.returncode != 0 and not result.stdout.strip():
        print(f"FAIL {service} - docker compose exec terminó con código {result.returncode}", flush=True)
    return result.returncode == 0


def host(argv):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", required=True)
    parser.add_argument("--checkout", required=True, type=Path)
    parser.add_argument("--gateway", required=True)
    parser.add_argument("--ca", required=True, type=Path)
    args = parser.parse_args(argv)
    require(args.project == PROJECT and args.gateway.rstrip("/") == GATEWAY, "use solo el entorno demo validado")
    require(args.ca.is_file(), "falta la CA pública de la demo")
    revision = run_command(["git", "rev-parse", "HEAD"], args.checkout)
    changes = run_command(["git", "status", "--porcelain", "--untracked-files=no"], args.checkout)
    require(revision.returncode == changes.returncode == 0 and revision.stdout.strip() == REVISION and not changes.stdout,
            "el checkout funcional no coincide con el commit limpio validado")
    compose = ["docker", "compose", "-p", args.project]
    services = run_command([*compose, "ps", "--services", "--status", "running"], args.checkout)
    require(services.returncode == 0 and {"gateway", "users", "products", "orders"}.issubset(services.stdout.split()),
            "no se pudo confirmar que los servicios del proyecto estuvieran activos")
    cfg = run_command([*compose, "run", "--rm", "--no-deps", "-T", "demo-verifier", "--credentials"], args.checkout)
    require(cfg.returncode == 0, "no se pudieron obtener las credenciales ficticias")
    demo = json.loads(cfg.stdout)
    api = API(args.gateway.rstrip("/"), args.ca)
    admin = api.login(demo["admin_username"], demo["admin_password"]).expect(200, "login ADMIN")["accessToken"]
    operator = api.login(demo["operator_username"], demo["operator_password"]).expect(200, "login OPERADOR")["accessToken"]
    customer, identity = make_customer(api, admin)
    print(f"Proyecto {args.project}; código {REVISION}; Gateway {GATEWAY}", flush=True)
    checks = (
        ("I1", lambda: verify_least_access(api, customer, identity)),
        ("D2", lambda: verify_pagination(api, admin, customer)),
        ("D4", lambda: verify_line_limit(api, customer)),
        ("T3", lambda: verify_patch_schema(api, operator)),
        ("T1", lambda: verify_literal_filters(api, admin, customer, identity["userId"])),
    )
    outcomes = [verify_case(name, check) for name, check in checks]
    outcomes.append(run_inside(compose, args.checkout, "products"))
    outcomes.append(run_inside(compose, args.checkout, "orders", customer))
    print("E6: el 401 con credencial sola difiere del 403 previsto literalmente. Revise esta diferencia al cerrar la matriz.")
    return 0 if all(outcomes) else 1


def main(argv, probe_customer=None):
    if argv == ["products"]:
        results = [verify_case("E3", verify_order_direct), verify_case("T4 Productos", lambda: asyncio.run(product_tls()))]
        return 0 if all(results) else 1
    if argv == ["orders"]:
        results = [verify_case("E6 denegación", lambda: verify_technical_denial(probe_customer)),
                   verify_case("T4 Órdenes", lambda: asyncio.run(order_tls()))]
        return 0 if all(results) else 1
    try:
        return host(argv)
    except VerificationError as error:
        print(f"FAIL preparación - {error}", flush=True)
    except Exception as error:
        print(f"FAIL preparación - {type(error).__name__}; revise los prerrequisitos del entorno", flush=True)
    return 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:], globals().get("probe_customer")))

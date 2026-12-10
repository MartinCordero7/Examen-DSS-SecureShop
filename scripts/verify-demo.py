"""Verify a demo through the API Gateway with Python's standard library."""
import argparse
import json
import os
import secrets
import ssl
import time
import urllib.error
import urllib.request
from decimal import Decimal
from pathlib import Path
from uuid import uuid4

DEMO = Path("/run/secureshop/demo")
API = "/api/v1"


def require(condition: bool, message: str) -> None:
    if not condition:
        raise RuntimeError(message)


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class Gateway:
    def __init__(self, base: str, ca_file: str | None = None):
        require(base.startswith("https://"), "La demostración requiere HTTPS con certificado verificable")
        self.base = base.rstrip("/")
        self.opener = urllib.request.build_opener(
            urllib.request.ProxyHandler({}), NoRedirect(),
            urllib.request.HTTPSHandler(context=ssl.create_default_context(cafile=ca_file)),
        )

    def call(self, method, path, expected, *, token=None, body=None, key=None):
        correlation = uuid4().hex
        headers = {"X-Request-Id": correlation, "Accept": "application/json"}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        if key:
            headers["Idempotency-Key"] = key
        data = json.dumps(body).encode() if body is not None else None
        if data is not None:
            headers["Content-Type"] = "application/json"
        request = urllib.request.Request(self.base + API + path, data=data, headers=headers, method=method)
        try:
            response = self.opener.open(request, timeout=30)
        except urllib.error.HTTPError as error:
            response = error
        with response:
            allowed = expected if isinstance(expected, tuple) else (expected,)
            require(response.status in allowed, f"{method} {path}: HTTP {response.status}, esperado {allowed}")
            require(response.headers.get("X-Request-Id") == correlation, "Se perdió X-Request-Id")
            return json.load(response) if response.status != 204 else None

    def login(self, username, password, role):
        result = self.call("POST", "/auth/login", 200, body={"identifier": username, "password": password})
        token = result["accessToken"]
        identity = self.call("GET", "/auth/me", 200, token=token)
        require(identity["userId"] == result["user"]["id"] and role in identity["roles"], "Identidad o rol inesperado")
        require(set(identity) == {"userId", "username", "email", "roles"}, "Exposición inesperada en la identidad")
        return token, identity

    def order(self, token, key, lines):
        result = self.call("POST", "/orders", (201, 202), token=token, key=key, body={"items": lines})
        for _ in range(30):
            if result["estado"] == "CONFIRMADA":
                return result
            require(result["estado"] == "PENDIENTE", "Orden con estado terminal inesperado")
            time.sleep(1)
            result = self.call("GET", f"/orders/{result['id']}", 200, token=token)
        raise RuntimeError("La orden no se confirmó dentro del plazo")


def demo_password(role: str) -> str:
    return (DEMO / f"DEMO_{role}_PASSWORD").read_text(encoding="utf-8").strip()


def seed_orders(gateway: Gateway) -> None:
    token, owner = gateway.login("demo.operador", demo_password("OPERATOR"), "OPERADOR")
    quantities = {"SS-DEMO-KIT": 1, "SS-DEMO-CUA": 2}
    products = {}
    for page in range(1, 1001):
        rows = gateway.call("GET", f"/products?page={page}&limit=100", 200, token=token)
        products.update({row["sku"]: row for row in rows if row["sku"] in quantities and row["estado"]})
        if products.keys() == quantities.keys() or len(rows) < 100:
            break
    require(products.keys() == quantities.keys(), "Faltan productos activos de la semilla de catálogo")
    lines = [{"product_id": products[sku]["id"], "cantidad": quantity} for sku, quantity in quantities.items()]
    order = gateway.order(token, "secureshop-demo-order-v1", lines)
    require(order["user_id"] == owner["userId"], "Propietario de la semilla incorrecto")
    print(f"Orden de ejemplo {order['id']} {order['estado']}, total {order['total']}.")


def verify(gateway: Gateway) -> None:
    admin, _ = gateway.login("demo.admin", demo_password("ADMIN"), "ADMIN")
    operator, _ = gateway.login("demo.operador", demo_password("OPERATOR"), "OPERADOR")
    available_roles = gateway.call("GET", "/roles?limit=100", 200, token=admin)["data"]
    role = next(role for role in available_roles if role["rol"] == "CLIENTE" and role["estado"])
    unique = uuid4()
    password = secrets.token_urlsafe(24)
    user = gateway.call("POST", "/users", 201, token=admin, body={
        "cedula": f"{unique.int % 10**10:010d}", "nombres": "Persona de prueba",
        "apellidos": "Demo O'Connor", "fechaNacimiento": "1990-01-01",
        "email": f"demo-{unique.hex}@example.test",
        "telefono": f"{(unique.int // 10**10) % 10**10:010d}", "roleId": role["id"], "password": password,
    })
    staff_record = gateway.call("GET", f"/users/{user['id']}", 200, token=operator)
    require(staff_record["id"] == user["id"], "El usuario agregado no puede consultarse")
    client, current = gateway.login(user["email"], password, "CLIENTE")
    require(current["userId"] == user["id"] and current["roles"] == ["CLIENTE"], "La asignación CLIENTE difiere")

    staff_catalog = gateway.call("GET", "/products?limit=100", 200, token=operator)
    added = gateway.call("POST", "/products", 201, token=operator, body={
        "sku": f"STRIDE-{unique.hex}", "nombre": "Producto de demostración STRIDE",
        "precio_venta": "7.25", "stock": 10, "stock_minimo": 0, "estado": True,
    })
    added = gateway.call("GET", f"/products/{added['id']}", 200, token=client)
    client_catalog = gateway.call("GET", "/products?limit=100", 200, token=client)
    products = [
        row for row in client_catalog
        if row["sku"].startswith("SS-DEMO-") and row["estado"] and row["stock_disponible"] >= 3
    ][:1]
    require(len(products) == 1, "Se necesita un producto activo de la semilla con stock")
    require(products[0]["id"] in {p["id"] for p in staff_catalog}, "El catálogo difiere por rol")
    products.append(added)

    lines = [{"product_id": row["id"], "cantidad": quantity} for row, quantity in zip(products, (2, 1))]
    key = uuid4().hex
    order = gateway.order(client, key, lines)
    require(order["user_id"] == user["id"], "La orden tiene un propietario incorrecto")
    details = {line["product_id"]: line for line in order["items"]}
    require(len(details) == len(order["items"]) == 2, "El detalle debía conservar dos productos")
    total = Decimal(0)
    for product, requested in zip(products, lines):
        line = details[product["id"]]
        price = Decimal(product["precio_venta"])
        subtotal = price * requested["cantidad"]
        require(line["product_name"] == product["nombre"], "El nombre histórico difiere")
        require(Decimal(line["precio_unitario"]) == price and Decimal(line["subtotal"]) == subtotal
                and line["cantidad"] == requested["cantidad"], "Un importe o cantidad difiere")
        total += subtotal
    require(Decimal(order["total"]) == total, "El total de la orden difiere")
    require(gateway.order(client, key, list(reversed(lines)))["id"] == order["id"], "Reintento creó otra orden")

    for product, requested in zip(products, lines):
        current_product = gateway.call("GET", f"/products/{product['id']}", 200, token=client)
        require(current_product["stock"] == product["stock"] - requested["cantidad"], "El stock final difiere")
    own = gateway.call("GET", "/orders/me", 200, token=client)
    require(order["id"] in {row["id"] for row in own}, "La orden no aparece en el historial del cliente")
    gateway.call("GET", f"/orders/{order['id']}", 200, token=client)

    foreign = gateway.order(admin, uuid4().hex, [{"product_id": products[0]["id"], "cantidad": 1}])
    gateway.call("GET", f"/orders/{foreign['id']}", 404, token=client)
    gateway.call("PATCH", f"/products/{products[0]['id']}", 403, token=client, body={"stock": 900})
    gateway.call("POST", "/user-roles", 403, token=client, body={"userId": user["id"], "roleId": role["id"]})
    print(f"Demostración verificada: orden {order['id']}, dos detalles, total {total} y restricciones aplicadas.")


def main() -> None:
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--credentials", action="store_true", help="Mostrar credenciales de demostración en esta terminal")
    mode.add_argument("--seed-orders", action="store_true", help="Crear la orden de ejemplo idempotente")
    args = parser.parse_args()
    require((DEMO / "mode").read_text(encoding="utf-8").strip() == "1", "El proyecto no está en modo demostración")
    if args.credentials:
        print(json.dumps({
            "admin_username": "demo.admin", "admin_password": demo_password("ADMIN"),
            "operator_username": "demo.operador", "operator_password": demo_password("OPERATOR"),
        }, indent=2))
        return
    gateway = Gateway(os.environ.get("SECURESHOP_VERIFY_URL", "https://gateway:8080"), os.environ.get("SECURESHOP_CA_FILE"))
    if args.seed_orders:
        seed_orders(gateway)
    else:
        verify(gateway)


if __name__ == "__main__":
    try:
        main()
    except (RuntimeError, OSError, KeyError, ValueError, StopIteration) as error:
        raise SystemExit(f"Falló la verificación de SecureShop ({type(error).__name__}): {error}") from None

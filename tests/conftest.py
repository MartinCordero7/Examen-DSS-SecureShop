import base64
import json
import os
import secrets
import ssl
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from uuid import uuid4

import pytest


@dataclass
class Result:
    status: int
    body: object
    headers: object

    def expect(self, status):
        assert self.status == status, f"HTTP {self.status}; se esperaba {status}"
        return self.body


class API:
    def __init__(self, url):
        self.url = url.rstrip("/")
        self.context = ssl.create_default_context(cafile=os.environ.get("SECURESHOP_CA_FILE"))

    def request(self, method, path, token=None, body=None, key=None, headers=None):
        time.sleep(0.055)
        request_headers = dict(headers or {})
        if token:
            request_headers["Authorization"] = f"Bearer {token}"
        if key:
            request_headers["Idempotency-Key"] = key
        data = json.dumps(body).encode() if body is not None else None
        if data is not None:
            request_headers["Content-Type"] = "application/json"
        request = urllib.request.Request(self.url + path, data, request_headers, method=method)
        try:
            response = urllib.request.urlopen(request, timeout=40, context=self.context)
        except urllib.error.HTTPError as error:
            response = error
        with response:
            contents = response.read()
            try:
                body = json.loads(contents) if contents else None
            except ValueError:
                body = None
            return Result(response.code, body, response.headers)

    def login(self, identifier, password):
        return self.request("POST", "/api/v1/auth/login", body={
            "identifier": identifier, "password": password,
        })


@dataclass
class Actor:
    id: str
    token: str


@dataclass
class People:
    admin: Actor
    operator: Actor
    customer: Actor
    other: Actor
    roles: dict


def make_user(api, admin, role, *, elevated_role=None):
    nonce = uuid4().int
    password = secrets.token_urlsafe(24)
    body = {
        "cedula": f"{nonce % 10**10:010d}",
        "nombres": "Persona Prueba", "apellidos": "Contrato SecureShop",
        "fechaNacimiento": "1990-01-01",
        "email": f"shop-{nonce:x}@example.test",
        "telefono": f"{(nonce // 10**10) % 10**10:010d}",
        "password": password, "roleId": role,
    }
    created = api.request("POST", "/api/v1/users", admin.token, body)
    user = created.expect(201)
    if elevated_role:
        api.request("POST", "/api/v1/user-roles", admin.token, {
            "userId": user["id"], "roleId": elevated_role,
        }).expect(201)
        api.request("DELETE", f"/api/v1/user-roles/{user['id']}/{role}", admin.token).expect(204)
    token = api.login(body["email"], password).expect(200)["accessToken"]
    return Actor(user["id"], token)


def token_payload(token):
    encoded = token.split(".")[1]
    return json.loads(base64.urlsafe_b64decode(encoded + "=" * (-len(encoded) % 4)))


def new_product(api, people, stock=5, active=True):
    product = api.request("POST", "/api/v1/products", people.operator.token, {
        "sku": uuid4().hex, "nombre": "Catálogo O'Connor", "precio_venta": "11.25",
        "stock": stock, "stock_minimo": 0, "estado": active,
    }).expect(201)
    return product["id"]


def buy(api, buyer, product, quantity=1, key=None):
    return api.request("POST", "/api/v1/orders", buyer.token, {
        "items": [{"product_id": product, "cantidad": quantity}],
    }, key=key or uuid4().hex)


@pytest.fixture(scope="session")
def api():
    url = os.environ.get("SECURESHOP_TEST_URL")
    if not url:
        pytest.skip("Defina SECURESHOP_TEST_URL para probar un despliegue de pruebas")
    return API(url)


@pytest.fixture(scope="session")
def people(api):
    username = os.environ["SECURESHOP_TEST_ADMIN"]
    password = os.environ["SECURESHOP_TEST_ADMIN_PASSWORD"]
    login = api.login(username, password).expect(200)
    admin = Actor(login["user"]["id"], login["accessToken"])
    listing = api.request("GET", "/api/v1/roles?limit=100", admin.token).expect(200)
    roles = {row["rol"]: row["id"] for row in listing["data"] if row["estado"]}
    return People(
        admin, make_user(api, admin, roles["CLIENTE"], elevated_role=roles["OPERADOR"]),
        make_user(api, admin, roles["CLIENTE"]),
        make_user(api, admin, roles["CLIENTE"]), roles,
    )


@pytest.fixture(scope="session")
def full_stack():
    if os.environ.get("SECURESHOP_TEST_STACK") != "1":
        pytest.skip("Requiere los tres servicios y el Gateway")


def pytest_collection_modifyitems(items):
    """Execute login saturation tests after authentication tests."""
    saturation_tests = {
        "test_gateway_rejects_oversized_order_and_throttles_login",
        "test_login_quota_returns_http_429",
    }

    items.sort(key=lambda item: item.name in saturation_tests)

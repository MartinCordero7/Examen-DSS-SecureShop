import itertools
import os
import re
import subprocess
import time
from pathlib import Path
from uuid import uuid4

import pytest

from conftest import buy, new_product

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture(scope="module")
def compose(full_stack):
    project = os.environ.get("SECURESHOP_TEST_PROJECT", "")
    env_file = os.environ.get("SECURESHOP_TEST_ENV_FILE", "")
    if not re.fullmatch(r"secureshop-test-[a-z0-9-]+", project):
        pytest.skip("Requiere un proyecto aislado secureshop-test-*")

    def run(*args, input_text=None):
        env_options = ["--env-file", env_file] if env_file else []
        command = ["docker", "compose", *env_options, "-p", project, *args]
        result = subprocess.run(
            command, cwd=ROOT, input=input_text, capture_output=True, text=True, encoding="utf-8", timeout=90,
        )
        assert result.returncode == 0, f"Error de Docker durante {args[0]}"
        return result.stdout.strip()
    return run


def test_technical_credentials_and_scopes(compose):
    test_body = r'''
import json, os, ssl, urllib.error, urllib.request, uuid
base = "https://127.0.0.1:8000/internal/v1"
reservation = str(uuid.uuid4())
product = str(uuid.uuid4())
def status(method, path, key=None, payload=None):
    headers = {"Content-Type": "application/json"}
    if key:
        headers["X-Service-Credential"] = key
    request = urllib.request.Request(base + path, json.dumps(payload).encode() if payload else None, headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=5, context=ssl.create_default_context(cafile=os.environ["TLS_CA_FILE"])) as response:
            return response.status, json.load(response)
    except urllib.error.HTTPError as error:
        error.close()
        return error.code, None

prefix = "/stock/reservations"
payload = {"reservation_id": reservation, "items": [{"product_id": product, "cantidad": 1}]}
assert status("POST", prefix, "a" * 64, payload)[0] == 401
assert status("POST", prefix, os.environ["ORDER_READ_TOKEN"], payload)[0] == 403
assert status("GET", f"/products/{product}/order-data", os.environ["ORDER_RESERVE_TOKEN"])[0] == 403
assert status("GET", f"/products/{product}/order-data", os.environ["ORDER_READ_TOKEN"])[0] == 404
assert status("POST", f"{prefix}/{reservation}/confirm", os.environ["ORDER_RELEASE_TOKEN"])[0] == 403
code, released = status("POST", f"{prefix}/{reservation}/release", os.environ["ORDER_RELEASE_TOKEN"])
assert code == 200 and released["estado"] == "LIBERADA"
code, late = status("POST", prefix, os.environ["ORDER_RESERVE_TOKEN"], payload)
assert code == 200 and late["estado"] == "LIBERADA"
base = "https://127.0.0.1:8000/api/v1"
assert status("POST", "/products/", os.environ["ORDER_RESERVE_TOKEN"], {
    "sku": "CREDENTIAL-CHECK", "nombre": "Producto de prueba", "precio_venta": "5",
    "stock": 10, "stock_minimo": 0
})[0] == 401
'''
    compose("exec", "-T", "products", "sh", "/opt/secureshop/application.sh", "python", "-c", test_body)


def test_services_cannot_reach_foreign_database_ports(compose):
    owners = {"users": "users_db", "products": "product_db", "orders": "orders_db"}
    addresses = {}
    for database in owners.values():
        container = compose("ps", "-q", database)
        assert container
        query = "{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}"
        addresses[database] = subprocess.check_output(
            ["docker", "inspect", "-f", query, container], text=True, timeout=10,
        ).strip()
        assert addresses[database]
    socket_probe = r'''
import socket, sys
host = sys.argv[1]
try:
    with socket.create_connection((host, 5432), timeout=2):
        connected = True
except OSError:
    connected = False
assert connected == (sys.argv[2] == "own")
'''
    for app, db in itertools.product(owners, owners.values()):
        privilege = "own" if owners[app] == db else "foreign"
        if app == "users":
            probe = """
const socket = require('node:net').connect(5432, process.argv[1]);
function done(connected) { socket.destroy(); process.exit(connected === (process.argv[2] === 'own') ? 0 : 1); }
socket.setTimeout(2000);
socket.on('connect', () => done(true)).on('error', () => done(false)).on('timeout', () => done(false));
"""
            compose("exec", "-T", app, "node", "-e", probe, addresses[db], privilege)
        else:
            compose("exec", "-T", app, "python", "-c", socket_probe, addresses[db], privilege)


def test_reservation_expiry_and_idempotent_release(api, people, compose):
    product = new_product(api, people, stock=1)
    test_body = r'''
import json, os, ssl, sys, urllib.request, uuid
from datetime import datetime, timezone
from sqlalchemy import update
from app.db.session import SessionLocal
from app.models.reservation import Reservation
from app.models import category, product, product_category

product_id = sys.argv[1]
reservation_id = uuid.uuid4()
base = "https://127.0.0.1:8000/internal/v1/stock/reservations"

def post(path, scope, payload=None):
    headers = {"Content-Type": "application/json", "X-Service-Credential": os.environ[scope]}
    data = json.dumps(payload).encode() if payload else None
    req = urllib.request.Request(base + path, data, headers, method="POST")
    with urllib.request.urlopen(req, timeout=5, context=ssl.create_default_context(cafile=os.environ["TLS_CA_FILE"])) as response:
        return json.load(response)

payload = {"reservation_id": str(reservation_id), "items": [{"product_id": product_id, "cantidad": 1}]}
assert post("", "ORDER_RESERVE_TOKEN", payload)["estado"] == "RESERVADA"
assert post("", "ORDER_RESERVE_TOKEN", payload)["estado"] == "RESERVADA"
with SessionLocal.begin() as db:
    db.execute(update(Reservation).where(Reservation.id == reservation_id).values(
        expires_at=datetime(2001, 1, 1, tzinfo=timezone.utc)
    ))
assert post(f"/{reservation_id}/confirm", "ORDER_CONFIRM_TOKEN")["estado"] == "EXPIRADA"
assert post(f"/{reservation_id}/release", "ORDER_RELEASE_TOKEN")["estado"] == "EXPIRADA"
'''
    compose("exec", "-T", "products", "sh", "/opt/secureshop/application.sh", "python", "-c", test_body, product)
    assert buy(api, people.customer, product).expect(201)["estado"] == "CONFIRMADA"


def wait_http(api, path, token=None, expected=200):
    for _ in range(40):
        try:
            response = api.request("GET", path, token)
            if response.status == expected:
                return response.body
        except OSError:
            pass
        time.sleep(1)
    pytest.fail("El servicio no se recuperó dentro del plazo de prueba")


def test_dependency_outages_and_restart_reconciliation(api, people, compose):
    client = people.customer
    compose("stop", "users")
    try:
        api.request("GET", "/api/v1/orders/me", client.token).expect(503)
    finally:
        compose("start", "users")
    wait_http(api, "/health/users")

    product = new_product(api, people, stock=1)
    key = uuid4().hex
    compose("stop", "products")
    try:
        order = buy(api, client, product, key=key).expect(202)
        assert order["estado"] == "PENDIENTE"
        assert not order["items"]
        assert order_rows(compose, order["id"]) == "0|0"
        api.request("GET", f"/api/v1/orders/{order['id']}", client.token).expect(200)
        listing = api.request("GET", "/api/v1/orders/me?estado=PENDIENTE", client.token).expect(200)
        assert order["id"] in {row["id"] for row in listing}
        compose("restart", "orders")
    finally:
        compose("start", "products")
    wait_http(api, "/health/products")
    for _ in range(40):
        result = api.request("GET", f"/api/v1/orders/{order['id']}", client.token)
        if result.status == 200 and result.body["estado"] == "CONFIRMADA":
            break
        time.sleep(1)
    else:
        pytest.fail("La orden pendiente no se confirmó tras el reinicio")
    assert buy(api, client, product, key=key).expect(201)["id"] == order["id"]
    assert order_rows(compose, order["id"]) == "1|1"


@pytest.mark.parametrize(("service", "database"), [
    ("users", "users_db"), ("products", "product_db"), ("orders", "orders_db"),
])
def test_versioned_procedures_execute_under_local_runtime_roles(service, database, compose):
    sql = (ROOT / f"tests/integration/sql/{service}.sql").read_text(encoding="utf-8")
    command = 'export PGPASSWORD="$(cat /run/secureshop/app/DB_PASSWORD)"; export PGSSLMODE=verify-full PGSSLROOTCERT=/run/secureshop/ca/ca.crt; exec psql -X -v ON_ERROR_STOP=1 -h 127.0.0.1 -U "$1" -d "$2"'
    compose("exec", "-T", database, "sh", "-c", command, "procedure-test", f"{service}_app", database,
            input_text=sql)


VERIFY_PG = ('export PGPASSWORD="$(cat /run/secureshop/app/DB_PASSWORD)" '
             'PGSSLMODE=verify-full PGSSLROOTCERT=/run/secureshop/ca/ca.crt; '
             'exec psql -XqAt -v ON_ERROR_STOP=1 -h 127.0.0.1 -U "$1" -d "$2"')


def orders_sql(compose, sql):
    return compose("exec", "-T", "orders_db", "sh", "-c", VERIFY_PG, "orders-integrity",
                   "orders_app", "orders_db", input_text=sql)


def order_rows(compose, order_id):
    return orders_sql(compose, f"""
        SELECT (SELECT count(*) FROM public.orders WHERE id = '{order_id}'),
               (SELECT count(*) FROM public.order_items WHERE order_id = '{order_id}');
    """)


def test_postgres_order_constraints_and_rollback(compose):
    sql = (ROOT / "tests/integration/sql/order-integrity.sql").read_text(encoding="utf-8")
    assert orders_sql(compose, sql) == "PK, FK, NOT NULL, CHECK, UNIQUE y rollback verificados"


@pytest.mark.parametrize(("case", "expected"), [("sin autorización", 401), ("cantidad inválida", 422),
                                                ("producto inexistente", 409)])
def test_rejected_order_leaves_no_header_or_items(api, people, compose, case, expected):
    request_id, key = uuid4().hex, uuid4().hex
    product = new_product(api, people)
    body = {"items": [{"product_id": product, "cantidad": 1}]}
    if case == "cantidad inválida":
        body["items"][0]["cantidad"] = 0
    if case == "producto inexistente":
        body["items"].append({"product_id": str(uuid4()), "cantidad": 1})
    result = api.request("POST", "/api/v1/orders", None if expected == 401 else people.customer.token,
                         body, key=key, headers={"X-Request-Id": request_id})
    result.expect(expected)
    assert orders_sql(compose, f"SELECT count(*) FROM public.orders WHERE idempotency_key = '{key}';") == "0"
    if expected == 409:
        assert order_rows(compose, result.headers["Location"].rsplit("/", 1)[-1]) == "0|0"
    row = api.request("GET", f"/api/v1/products/{product}", people.customer.token).expect(200)
    assert (row["stock"], row["stock_disponible"]) == (5, 5)


@pytest.mark.parametrize(("service", "database"), [
    ("users", "users_db"), ("products", "product_db"), ("orders", "orders_db"),
])
def test_database_runtime_uses_tls_without_ddl_permissions(service, database, compose):
    sql = """SELECT ssl FROM pg_stat_ssl WHERE pid=pg_backend_pid();
    SELECT rolsuper,rolcreatedb,rolcreaterole,has_schema_privilege(current_user,'public','CREATE')
    FROM pg_roles WHERE rolname=current_user;"""
    result = compose("exec", "-T", database, "sh", "-c", VERIFY_PG, "db-tls", f"{service}_app", database,
                     input_text=sql)
    assert result.splitlines() == ["t", "f|f|f|f"]
    reject = r'''
export PGPASSWORD="$(cat /run/secureshop/app/DB_PASSWORD)" PGSSLMODE=disable
if psql -XqAt -h 127.0.0.1 -U "$1" -d "$2" -c 'SELECT 1' >/dev/null 2>&1; then exit 1; fi
'''
    compose("exec", "-T", database, "sh", "-ec", reject, "db-plaintext", f"{service}_app", database)


def test_audit_persists_changes_attributed_to_two_operators_and_correlates_order(api, people, compose):
    product = new_product(api, people, stock=7)
    first, second, order_request = uuid4().hex, uuid4().hex, uuid4().hex
    api.request("PATCH", f"/api/v1/products/{product}", people.operator.token, {"nombre": "Auditoría A"},
                headers={"X-Request-Id": first}).expect(200)
    operator_role = people.roles["OPERADOR"]
    api.request("POST", "/api/v1/user-roles", people.admin.token, {
        "userId": people.customer.id, "roleId": operator_role,
    }).expect(201)
    try:
        api.request("PATCH", f"/api/v1/products/{product}", people.customer.token, {"nombre": "Auditoría B"},
                    headers={"X-Request-Id": second}).expect(200)
    finally:
        api.request("DELETE", f"/api/v1/user-roles/{people.customer.id}/{operator_role}", people.admin.token).expect(204)
    order = api.request("POST", "/api/v1/orders", people.customer.token, {
        "items": [{"product_id": product, "cantidad": 1}],
    }, key=uuid4().hex, headers={"X-Request-Id": order_request}).expect(201)
    product_events = compose(
        "exec", "-T", "product_db", "sh", "-c", VERIFY_PG, "audit", "products_app", "product_db",
        input_text=f"""
        SELECT actor_id, fields_before->>'nombre', fields_after->>'nombre', extract(timezone from occurred_at)
        FROM product_audit WHERE request_id in ('{first}', '{second}') ORDER BY occurred_at;
        """,
    ).splitlines()
    assert product_events == [
        f"{people.operator.id}|Catálogo O'Connor|Auditoría A|0",
        f"{people.customer.id}|Auditoría A|Auditoría B|0",
    ]
    order_events = compose(
        "exec", "-T", "orders_db", "sh", "-c", VERIFY_PG, "audit", "orders_app", "orders_db",
        input_text=f"""
        SELECT actor_id, outcome, extract(timezone from occurred_at)
        FROM order_audit WHERE request_id = '{order_request}' AND order_id = '{order['id']}' ORDER BY occurred_at;
        """,
    ).splitlines()
    assert order_events == [f"{people.customer.id}|PENDIENTE|0", f"{people.customer.id}|CONFIRMADA|0"]
    for service in ("gateway", "users", "products", "orders"):
        logs = compose("logs", "--no-color", service)
        if order_request not in logs or people.customer.token in logs:
            pytest.fail(f"Correlación o exclusión de secretos incorrecta en {service}")

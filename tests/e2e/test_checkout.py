from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from uuid import uuid4

import pytest

from conftest import buy, new_product

pytestmark = pytest.mark.usefixtures("full_stack")
ORDERS = "/api/v1/orders"
PRODUCTS = "/api/v1/products"


def test_catalog_roles_and_categories(api, people):
    product = new_product(api, people)
    api.request("PATCH", f"{PRODUCTS}/{product}", people.customer.token, {"stock": 999}).expect(403)
    api.request("DELETE", f"{PRODUCTS}/{product}", people.operator.token).expect(403)
    api.request("PATCH", f"{PRODUCTS}/{product}", people.operator.token, {"stock": 99}).expect(403)
    code = uuid4().hex
    payload = {"codigo": code, "nombre": "Categoría prueba"}
    api.request("POST", "/api/v1/categories", people.operator.token, payload).expect(403)
    category = api.request("POST", "/api/v1/categories", people.admin.token, payload).expect(201)
    category_id = category["id"]
    link = {"product_id": product, "category_id": category_id}
    api.request("POST", "/api/v1/product-categories", people.operator.token, link).expect(403)
    relation = api.request("POST", "/api/v1/product-categories", people.admin.token, link).expect(201)
    api.request("GET", f"/api/v1/product-categories/by-product/{product}", people.customer.token).expect(403)
    result = api.request("GET", f"/api/v1/product-categories/by-product/{product}", people.admin.token).expect(200)
    assert relation["id"] in {item["id"] for item in result}
    api.request("GET", f"/api/v1/categories/{category_id}", people.customer.token).expect(403)
    api.request("DELETE", f"/api/v1/product-categories/{relation['id']}", people.operator.token).expect(403)
    api.request("DELETE", f"/api/v1/product-categories/{relation['id']}", people.admin.token).expect(204)


def test_create_order_idempotency_roles_and_historical_price(api, people):
    product = new_product(api, people)
    key = uuid4().hex
    client = people.customer
    confirmed = buy(api, client, product, 2, key).expect(201)
    assert confirmed["estado"] == "CONFIRMADA"
    assert confirmed["user_id"] == client.id
    assert Decimal(confirmed["total"]) == Decimal("22.50")
    assert buy(api, client, product, 2, key).expect(201)["id"] == confirmed["id"]
    buy(api, client, product, 1, key).expect(409)
    api.request("PATCH", f"{PRODUCTS}/{product}", people.operator.token, {
        "precio_venta": "99.99", "nombre": "Nombre posterior",
    }).expect(200)
    found = api.request("GET", f"{ORDERS}/{confirmed['id']}", client.token).expect(200)
    assert found["items"][0]["precio_unitario"] == "11.25"
    assert found["items"][0]["product_name"] == "Catálogo O'Connor"

    staff_order = buy(api, people.operator, product).expect(201)
    assert staff_order["user_id"] == people.operator.id
    admin_order = buy(api, people.admin, product).expect(201)
    assert admin_order["user_id"] == people.admin.id
    api.request("GET", f"{ORDERS}/{staff_order['id']}", client.token).expect(404)
    api.request("GET", f"{ORDERS}?user_id={people.operator.id}", client.token).expect(403)
    own = api.request("GET", f"{ORDERS}/me?estado=CONFIRMADA", client.token).expect(200)
    assert own and {order["user_id"] for order in own} == {client.id}
    api.request("GET", f"{ORDERS}?limit=101", client.token).expect(422)
    for staff in (people.admin, people.operator):
        rows = api.request("GET", f"{ORDERS}?user_id={client.id}&estado=CONFIRMADA", staff.token).expect(200)
        assert confirmed["id"] in {order["id"] for order in rows}


@pytest.mark.parametrize("case", ["missing", "inactive", "deleted", "stock"])
def test_inventory_conflict(api, people, case):
    product = str(uuid4()) if case == "missing" else new_product(
        api, people, stock=0 if case == "stock" else 1, active=case != "inactive",
    )
    if case == "deleted":
        api.request("DELETE", f"{PRODUCTS}/{product}", people.admin.token).expect(200)
    if case == "inactive":
        api.request("GET", f"{PRODUCTS}/{product}", people.customer.token).expect(404)
        api.request("GET", f"{PRODUCTS}/{product}", people.operator.token).expect(200)
    buy(api, people.customer, product).expect(409)


def test_failed_multi_item_reservation_leaves_stock_available(api, people):
    product = new_product(api, people, stock=1)
    api.request("POST", ORDERS, people.customer.token, {"items": [
        {"product_id": product, "cantidad": 1},
        {"product_id": str(uuid4()), "cantidad": 1},
    ]}, key=uuid4().hex).expect(409)
    buy(api, people.customer, product).expect(201)


def test_two_product_order_requires_current_role_and_preserves_each_line(api, people):
    first, second = new_product(api, people), new_product(api, people)
    payload = {"items": [{"product_id": first, "cantidad": 2}, {"product_id": second, "cantidad": 1}]}
    actor = people.customer
    role = people.roles["CLIENTE"]
    assignment = f"/api/v1/user-roles/{actor.id}/{role}"
    api.request("DELETE", assignment, people.admin.token).expect(204)
    try:
        api.request("POST", ORDERS, actor.token, payload, key=uuid4().hex).expect(403)
    finally:
        api.request("POST", "/api/v1/user-roles", people.admin.token, {"userId": actor.id, "roleId": role}).expect(201)
    order = api.request("POST", ORDERS, actor.token, payload, key=uuid4().hex).expect(201)
    assert Decimal(order["total"]) == Decimal("33.75")
    assert {line["product_id"]: line["cantidad"] for line in order["items"]} == {first: 2, second: 1}


def test_concurrent_last_unit_and_same_key(api, people):
    client = people.customer
    product = new_product(api, people, stock=1)
    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(lambda _: buy(api, client, product), range(2)))
    assert sorted(result.status for result in results) == [201, 409]
    assert api.request("GET", f"{PRODUCTS}/{product}", client.token).expect(200)["stock"] == 0

    another = new_product(api, people, stock=1)
    key = uuid4().hex
    with ThreadPoolExecutor(max_workers=2) as executor:
        duplicates = list(executor.map(lambda _: buy(api, client, another, key=key), range(2)))
    assert all(result.status in {201, 202} for result in duplicates)
    assert len({result.body["id"] for result in duplicates}) == 1
    assert buy(api, client, another, key=key).expect(201)["id"] == duplicates[0].body["id"]


@pytest.mark.parametrize("changes", [
    {"cantidad": 0}, {"cantidad": -1}, {"cantidad": True},
    {"precio_unitario": "0.01"}, {"subtotal": "0.01"}, {"product_id": "not-a-uuid"},
])
def test_line_validation(api, people, changes):
    line = {"product_id": str(uuid4()), "cantidad": 1}
    line.update(changes)
    api.request("POST", ORDERS, people.customer.token, {"items": [line]}, key=uuid4().hex).expect(422)


def test_order_creation_whitelist_and_required_key(api, people):
    line = {"product_id": str(uuid4()), "cantidad": 1}
    for field, value in {"user_id": people.admin.id, "total": "0", "estado": "CONFIRMADA"}.items():
        api.request("POST", ORDERS, people.customer.token, {"items": [line], field: value}, key=uuid4().hex).expect(422)
    api.request("POST", ORDERS, people.customer.token, {"items": []}, key=uuid4().hex).expect(422)
    api.request("POST", ORDERS, people.customer.token, {"items": [line, line]}, key=uuid4().hex).expect(422)
    api.request("POST", ORDERS, people.customer.token, {"items": [line]}).expect(422)

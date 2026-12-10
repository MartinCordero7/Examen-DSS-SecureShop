from uuid import uuid4

import pytest

pytestmark = pytest.mark.usefixtures("full_stack")


def test_internal_and_unknown_routes_are_blocked(api):
    for path in (
        "/internal/v1/stock/reservations", f"/internal/v1/products/{uuid4()}/order-data",
        "/api/v1/internal/v1/stock/reservations", "/unknown", "/docs", "/openapi.json",
        "/api/v1/auth/internal/me", "/backup.sql", "/dumps/users.dump",
    ):
        api.request("GET", path, headers={"X-Service-Credential": "A" * 64}).expect(404)


def test_request_id_and_identity_header_controls(api, people):
    result = api.request("GET", "/api/v1/orders/me", headers={
        "X-Request-Id": "invalid request id", "X-User-Id": people.admin.id, "X-Roles": "ADMIN",
    })
    result.expect(401)
    assert result.headers["X-Request-Id"] != "invalid request id"
    result = api.request("GET", "/api/v1/orders/me", people.customer.token, headers={"X-Request-Id": "audit-test"})
    result.expect(200)
    assert result.headers["X-Request-Id"] == "audit-test"
    assert result.headers["X-Content-Type-Options"] == "nosniff"


def test_gateway_rejects_oversized_order_and_throttles_login(api):
    oversized = {"items": [], "padding": "a" * (34 * 1024)}
    api.request("POST", "/api/v1/orders", body=oversized).expect(413)
    statuses = [api.login("test-no-user", "invalid").status for _ in range(8)]
    assert set(statuses) <= {401, 429}
    assert 429 in statuses

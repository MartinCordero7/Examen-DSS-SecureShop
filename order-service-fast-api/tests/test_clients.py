from uuid import uuid4

import httpx
import pytest
from pydantic import ValidationError
from sqlalchemy.dialects import postgresql

from app.clients import DependencyError, checked_identity
from app.repository import WRITE_ORDER, scoped_orders, unmaterialized_intents
from app.schemas import OrderCreate


def test_identity_client_propagates_token_and_request_id():
    def identify(request):
        assert request.url.path == "/api/v1/auth/internal/me"
        assert request.headers["authorization"] == "Bearer unit-token"
        assert request.headers["x-request-id"] == "unit-order"
        assert request.headers["x-service-credential"] == "unit-service"
        return httpx.Response(200, json={
            "userId": str(uuid4()), "email": "unit@example.test", "username": "unit", "roles": ["CLIENTE"],
        })

    with httpx.Client(base_url="http://users", transport=httpx.MockTransport(identify)) as client:
        assert checked_identity(client, "unit-token", "unit-order", "unit-service").roles == ["CLIENTE"]


@pytest.mark.parametrize(("upstream_status", "expected"), [(401, 401), (429, 503), (503, 503), (200, 502), (302, 502)])
def test_invalid_identity_response_denies_access(upstream_status, expected):
    transport = httpx.MockTransport(lambda _: httpx.Response(upstream_status, json={"roles": ["ADMIN"]}))
    with httpx.Client(base_url="http://users", transport=transport) as client, pytest.raises(DependencyError) as failure:
        checked_identity(client, "unit-token", "unit-order", "unit-service")
    assert failure.value.status == expected


def test_timeout_fails_closed():
    def timeout(request):
        raise httpx.ReadTimeout("unavailable", request=request)

    with httpx.Client(base_url="http://users", transport=httpx.MockTransport(timeout)) as client:
        with pytest.raises(DependencyError) as failure:
            checked_identity(client, "unit-token", "unit-order", "unit-service")
    assert failure.value.status == 503


def test_sql_scope_binds_owner_without_inline_interpolation():
    customer = uuid4()
    query = scoped_orders(customer).compile(dialect=postgresql.dialect())
    assert "WHERE orders.user_id = " in str(query)
    assert str(customer) not in str(query)
    assert customer in query.params.values()
    intent_query = unmaterialized_intents(customer).compile(dialect=postgresql.dialect())
    assert "WHERE order_intents.user_id = " in str(intent_query)
    assert str(customer) not in str(intent_query)
    assert customer in intent_query.params.values()


def test_order_procedure_binds_historical_names_and_identifiers():
    order = uuid4()
    snapshot = [{"product_name": "O'Connor", "precio_unitario": "0.29"}]
    query = WRITE_ORDER.params(order_id=order, snapshot=snapshot).compile(dialect=postgresql.dialect())
    assert "CALL public.sp_crear_orden(" in str(query)
    assert "O'Connor" not in str(query)
    assert str(order) not in str(query)
    assert query.params["order_id"] == order and query.params["snapshot"] == snapshot


def test_order_input_rejects_external_prices_and_audit_attribution():
    line = {"product_id": str(uuid4()), "cantidad": 1}
    for body in (
        {"items": [line | {"precio_unitario": "0.01"}]},
        {"items": [line], "total": "0.01"},
        {"items": [line], "actor_id": str(uuid4()), "occurred_at": "2001-01-01T00:00:00Z"},
    ):
        with pytest.raises(ValidationError):
            OrderCreate.model_validate(body)

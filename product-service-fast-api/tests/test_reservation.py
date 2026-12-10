from datetime import datetime, timezone
from decimal import Decimal
from unittest.mock import Mock
from uuid import uuid4

import pytest
from pydantic import ValidationError
from sqlalchemy.dialects import postgresql

from app.crud.product import update_product
from app.crud.reservation import RESERVE_STOCK, close_if_expired, finish
from app.models import category, product, product_category  # noqa: F401
from app.models.product import Product
from app.models.reservation import Reservation, ReservationState
from app.schemas.product import ProductUpdate
from app.schemas.reservation import StockRequest


@pytest.mark.parametrize("quantity", [0, -1, 1001, True, "2"])
def test_reservation_quantity_is_a_bounded_integer(quantity):
    with pytest.raises(ValidationError):
        StockRequest.model_validate({
            "reservation_id": str(uuid4()),
            "items": [{"product_id": str(uuid4()), "cantidad": quantity}],
        })


def test_duplicate_products_are_rejected_before_writing():
    item = {"product_id": str(uuid4()), "cantidad": 1}
    with pytest.raises(ValidationError):
        StockRequest.model_validate({"reservation_id": str(uuid4()), "items": [item, item]})


def test_confirmed_reservation_never_releases_stock_even_after_expiration():
    db = Mock()
    reservation = Reservation(
        id=uuid4(), estado=ReservationState.CONFIRMED,
        expires_at=datetime(2001, 1, 1, tzinfo=timezone.utc),
    )
    assert close_if_expired(db, reservation).estado == ReservationState.CONFIRMED
    assert finish(db, reservation, ReservationState.RELEASED).estado == ReservationState.CONFIRMED
    assert db.mock_calls == []


def test_reservation_procedure_keeps_uuid_and_document_as_bound_values():
    reservation_id = uuid4()
    items = [{"product_id": str(uuid4()), "cantidad": 2}]
    query = RESERVE_STOCK.params(reservation_id=reservation_id, items=items).compile(dialect=postgresql.dialect())
    assert "CALL public.sp_reservar_stock(" in str(query)
    assert str(reservation_id) not in str(query)
    assert items[0]["product_id"] not in str(query)
    assert query.params == {"reservation_id": reservation_id, "items": items}


def test_available_stock_excludes_holds_and_inactive_catalog_items():
    item = Product(estado=True, stock=7, stock_reserved=3)
    assert item.stock_disponible == 4
    item.estado = False
    assert item.stock_disponible == 0


def test_catalog_audit_is_enlisted_before_commit_with_exact_price():
    item = Product(id=uuid4(), precio_venta=Decimal("11.25"), nombre="Antes")
    actor = uuid4()
    db = Mock()
    update_product(db, item, ProductUpdate(nombre="Después", precio_venta=Decimal("12.30")), actor, "audit-unit")
    record = db.add.call_args.args[0]
    assert record.actor_id == actor and record.product_id == item.id and record.request_id == "audit-unit"
    assert record.fields_before == {"nombre": "Antes", "precio_venta": "11.25"}
    assert record.fields_after == {"nombre": "Después", "precio_venta": "12.30"}
    assert db.method_calls[0][0] == "add" and db.method_calls[1][0] == "commit"


def test_catalog_update_rejects_internal_stock_reservation_fields():
    with pytest.raises(ValidationError):
        ProductUpdate.model_validate({"stock_reserved": 1, "nombre": "Intento"})

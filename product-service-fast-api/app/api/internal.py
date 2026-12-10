from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.crud.product import read_order_product
from app.crud.reservation import StockConflict, close_if_expired, finish, lock_reservation, release, reserve
from app.models.reservation import ReservationState
from app.schemas.reservation import OrderData, ReservationRead, StockRequest
from app.security.service_credentials import require_scope

router = APIRouter(prefix="/internal/v1", include_in_schema=False)
Database = Annotated[Session, Depends(get_db)]
reserve_access = Depends(require_scope("stock:reserve"))
reservation_path = "/stock/reservations/{reservation_id}"


@router.get("/products/{product_id}/order-data", dependencies=[Depends(require_scope("products:order-read"))])
def product_for_order(product_id: UUID, db: Database) -> OrderData:
    product = read_order_product(db, product_id)
    if product is None:
        raise HTTPException(404, "Producto no encontrado")
    return OrderData.model_validate(product)


@router.post("/stock/reservations", dependencies=[reserve_access])
def create_reservation(payload: StockRequest, db: Database) -> ReservationRead:
    try:
        with db.begin():
            return ReservationRead.model_validate(reserve(db, payload))
    except StockConflict:
        raise HTTPException(409, "No se pudo reservar el inventario solicitado") from None


@router.get(reservation_path, dependencies=[reserve_access])
def reservation_status(reservation_id: UUID, db: Database) -> ReservationRead:
    with db.begin():
        reservation = lock_reservation(db, reservation_id)
        if reservation is None:
            raise HTTPException(404, "Reserva no encontrada")
        return ReservationRead.model_validate(close_if_expired(db, reservation))


@router.post(reservation_path + "/confirm", dependencies=[Depends(require_scope("stock:confirm"))])
def confirm_reservation(reservation_id: UUID, db: Database) -> ReservationRead:
    with db.begin():
        reservation = lock_reservation(db, reservation_id)
        if reservation is None:
            raise HTTPException(404, "Reserva no encontrada")
        return ReservationRead.model_validate(finish(db, reservation, ReservationState.CONFIRMED))


@router.post(reservation_path + "/release", dependencies=[Depends(require_scope("stock:release"))])
def release_reservation(reservation_id: UUID, db: Database) -> ReservationRead:
    with db.begin():
        return ReservationRead.model_validate(release(db, reservation_id))

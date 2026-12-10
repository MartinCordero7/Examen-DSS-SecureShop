from uuid import UUID

from sqlalchemy import Uuid, bindparam, func, select, text
from sqlalchemy.dialects.postgresql import JSONB, insert
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from app.models.product import Product
from app.models.reservation import Reservation, ReservationState
from app.schemas.reservation import StockRequest

RESERVE_STOCK = text("CALL public.sp_reservar_stock(:reservation_id, :items)").bindparams(
    bindparam("reservation_id", type_=Uuid()),
    bindparam("items", type_=JSONB()),
)


class StockConflict(Exception):
    pass


def lock_reservation(db: Session, reservation_id: UUID) -> Reservation | None:
    return db.scalar(select(Reservation).where(Reservation.id == reservation_id).with_for_update())


def lock_products(db: Session, product_ids) -> list[Product]:
    return list(db.scalars(
        select(Product).where(Product.id.in_(product_ids)).order_by(Product.id).with_for_update()
    ))


def reserve(db: Session, request: StockRequest) -> Reservation:
    try:
        db.execute(RESERVE_STOCK, {
            "reservation_id": request.reservation_id,
            "items": [item.model_dump(mode="json") for item in request.items],
        })
    except DBAPIError as error:
        if getattr(error.orig, "sqlstate", None) == "SS409":
            raise StockConflict from None
        raise
    reservation = lock_reservation(db, request.reservation_id)
    if reservation is None:
        raise RuntimeError("La reserva creada no es visible")
    return close_if_expired(db, reservation)


def close_if_expired(db: Session, reservation: Reservation) -> Reservation:
    if reservation.estado == ReservationState.HELD and reservation.expires_at <= db.scalar(select(func.clock_timestamp())):
        return finish(db, reservation, ReservationState.EXPIRED)
    return reservation


def finish(db: Session, reservation: Reservation, target: ReservationState) -> Reservation:
    if reservation.estado != ReservationState.HELD:
        return reservation
    quantities = {item.product_id: item.cantidad for item in reservation.items}
    products = lock_products(db, quantities)
    if target == ReservationState.CONFIRMED and reservation.expires_at <= db.scalar(select(func.clock_timestamp())):
        target = ReservationState.EXPIRED
    for product in products:
        quantity = quantities[product.id]
        product.stock_reserved -= quantity
        if target == ReservationState.CONFIRMED:
            product.stock -= quantity
    reservation.estado = target
    return reservation


def release(db: Session, reservation_id: UUID) -> Reservation:
    # El marcador cierra el UUID incluso si la petición de reserva aún va en tránsito.
    db.execute(
        insert(Reservation).values(
            id=reservation_id, estado=ReservationState.RELEASED, expires_at=func.clock_timestamp(),
        ).on_conflict_do_nothing(index_elements=[Reservation.id])
    )
    return finish(db, lock_reservation(db, reservation_id), ReservationState.RELEASED)


def expire_reservations(sessions) -> None:
    for _ in range(32):
        with sessions.begin() as db:
            reservation = db.scalar(
                select(Reservation).where(
                    Reservation.estado == ReservationState.HELD,
                    Reservation.expires_at <= func.clock_timestamp(),
                ).order_by(Reservation.expires_at, Reservation.id).limit(1).with_for_update(skip_locked=True)
            )
            if reservation is None:
                return
            finish(db, reservation, ReservationState.EXPIRED)

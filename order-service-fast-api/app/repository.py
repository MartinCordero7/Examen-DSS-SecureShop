from uuid import UUID, uuid4

from sqlalchemy import Select, Uuid, bindparam, select, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from app.models import Order
from app.schemas import OrderFilters, Reservation

WRITE_ORDER = text("""
    CALL public.sp_crear_orden(
        :order_id, :user_id, CAST(:key AS text), CAST(:request_id AS text), :items, :snapshot, NULL, NULL
    )
""").bindparams(
    bindparam("order_id", type_=Uuid()), bindparam("user_id", type_=Uuid()),
    bindparam("items", type_=JSONB()), bindparam("snapshot", type_=JSONB(none_as_null=True)),
)


class IdempotencyConflict(Exception):
    pass


def obtain_order(
    db: Session, user_id: UUID, key: str, items: list[dict], request_id: str,
) -> tuple[Order, bool]:
    try:
        order_id, created = db.execute(WRITE_ORDER, {
            "order_id": uuid4(), "user_id": user_id, "key": key, "request_id": request_id,
            "items": items, "snapshot": None,
        }).one()
    except DBAPIError as error:
        if getattr(error.orig, "sqlstate", None) == "SS409":
            raise IdempotencyConflict from None
        raise
    return db.scalars(select(Order).where(Order.id == order_id)).one(), created


def persist_snapshot(db: Session, order: Order, reservation: Reservation) -> None:
    db.execute(WRITE_ORDER, {
        "order_id": order.id, "user_id": order.user_id, "key": order.idempotency_key,
        "request_id": order.request_id, "items": order.requested_items,
        "snapshot": [item.model_dump(mode="json") for item in reservation.items],
    }).one()
    db.refresh(order, ["prepared", "attempts", "total", "items", "fecha_actualizacion"])


def scoped_orders(owner: UUID | None) -> Select:
    statement = select(Order)
    if owner is not None:
        statement = statement.where(Order.user_id == owner)
    return statement


def list_orders(db: Session, owner: UUID | None, filters: OrderFilters) -> list[Order]:
    statement = scoped_orders(owner)
    if filters.estado is not None:
        statement = statement.where(Order.estado == filters.estado)
    if filters.desde is not None:
        statement = statement.where(Order.fecha_creacion >= filters.desde)
    if filters.hasta is not None:
        statement = statement.where(Order.fecha_creacion < filters.hasta)
    return list(db.scalars(
        statement.order_by(Order.fecha_creacion.desc(), Order.id.desc())
        .offset(filters.offset).limit(filters.limit)
    ))

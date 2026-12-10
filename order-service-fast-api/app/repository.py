from uuid import UUID, uuid4

from sqlalchemy import Select, Uuid, bindparam, func, select, text, union_all
from sqlalchemy.dialects.postgresql import JSONB, insert
from sqlalchemy.orm import Session

from app.domain import OrderState
from app.models import Order, OrderIntent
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
) -> tuple[UUID, bool]:
    order_id = db.scalar(insert(OrderIntent).values(
        id=uuid4(), user_id=user_id, idempotency_key=key, request_id=request_id, requested_items=items,
        estado=OrderState.PENDING, materialized=False, abort_requested=False, attempts=0,
        next_attempt_at=func.clock_timestamp() + text("interval '5 seconds'"),
    ).on_conflict_do_nothing(index_elements=[OrderIntent.user_id, OrderIntent.idempotency_key]).returning(OrderIntent.id))
    if order_id is not None:
        return order_id, True
    intent = db.scalars(select(OrderIntent).where(
        OrderIntent.user_id == user_id, OrderIntent.idempotency_key == key,
    )).one()
    if intent.requested_items != items:
        raise IdempotencyConflict
    return intent.id, False


def persist_snapshot(db: Session, intent: OrderIntent, reservation: Reservation) -> Order:
    parameters = {
        "order_id": intent.id, "user_id": intent.user_id, "key": intent.idempotency_key,
        "request_id": intent.request_id, "items": intent.requested_items, "snapshot": None,
    }
    db.execute(WRITE_ORDER, parameters).one()
    parameters["snapshot"] = [item.model_dump(mode="json") for item in reservation.items]
    db.execute(WRITE_ORDER, parameters).one()
    order = db.get_one(Order, intent.id)
    order.next_attempt_at = func.clock_timestamp()
    intent.materialized = True
    return order


def scoped_orders(owner: UUID | None, model: type[Order] | type[OrderIntent] = Order) -> Select:
    statement = select(model)
    if owner is not None:
        statement = statement.where(model.user_id == owner)
    return statement


def unmaterialized_intents(owner: UUID | None = None) -> Select:
    return scoped_orders(owner, OrderIntent).where(OrderIntent.materialized.is_(False))


def get_order(db: Session, order_id: UUID, owner: UUID | None = None) -> Order | OrderIntent | None:
    orders = scoped_orders(owner).where(Order.id == order_id)
    intents = unmaterialized_intents(owner).where(OrderIntent.id == order_id)
    return db.scalar(intents) or db.scalar(orders)


def list_orders(db: Session, owner: UUID | None, filters: OrderFilters) -> list[Order | OrderIntent]:
    def filtered(statement, model):
        statement = statement.with_only_columns(model.id, model.fecha_creacion)
        if filters.estado is not None:
            statement = statement.where(model.estado == filters.estado)
        if filters.desde is not None:
            statement = statement.where(model.fecha_creacion >= filters.desde)
        if filters.hasta is not None:
            statement = statement.where(model.fecha_creacion < filters.hasta)
        return statement

    page = union_all(filtered(scoped_orders(owner), Order), filtered(unmaterialized_intents(owner), OrderIntent)).subquery()
    results = db.execute(select(Order, OrderIntent).select_from(page)
                         .outerjoin(Order, Order.id == page.c.id).outerjoin(OrderIntent, OrderIntent.id == page.c.id)
                         .order_by(page.c.fecha_creacion.desc(), page.c.id.desc())
                         .offset(filters.offset).limit(filters.limit))
    return [order or intent for order, intent in results]

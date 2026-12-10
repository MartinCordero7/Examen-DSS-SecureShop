import logging
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from uuid import UUID

from sqlalchemy import func, select, union_all
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.clients import DependencyError, InventoryClient, InventoryConflict
from app.domain import OrderState, ReservationState, line_total
from app.models import Order, OrderIntent
from app.repository import persist_snapshot, unmaterialized_intents
from app.schemas import Reservation

LOG = logging.getLogger("uvicorn.error")
MAX_ATTEMPTS = 5
TERMINAL_RESERVATIONS = {ReservationState.RELEASED, ReservationState.EXPIRED}


class OrderCoordinator:
    def __init__(self, sessions, inventory: InventoryClient):
        self.sessions = sessions
        self.inventory = inventory

    def advance(self, order_id: UUID, *, new_order: bool = False) -> None:
        preparing = False
        try:
            for _ in range(3):
                with self.sessions.begin() as db:
                    order = self._lock_request(db, order_id)
                    now = datetime.now(timezone.utc)
                    if order is None or order.estado != OrderState.PENDING:
                        return
                    if not new_order and order.next_attempt_at > now:
                        return
                    new_order = False
                    preparing = not order.abort_requested and not order.prepared
                    try:
                        again = self._step(db, order)
                    except DependencyError as error:
                        self._retry(order, now, error)
                        again = False
                    if again:
                        order.next_attempt_at = now
                    db.flush()
                preparing = False
                if order.estado != OrderState.PENDING:
                    LOG.info(
                        "order_resolved at=%s order_id=%s request_id=%s actor=%s state=%s",
                        datetime.now(timezone.utc).isoformat(), order.id, order.request_id, order.user_id, order.estado,
                    )
                if not again:
                    return
        except SQLAlchemyError:
            LOG.error("order_database_write_failed order_id=%s", order_id)
            if preparing:
                self._abort_unprepared(order_id)

    @staticmethod
    def _lock_request(db: Session, order_id: UUID) -> Order | OrderIntent | None:
        intent = db.scalar(select(OrderIntent).where(OrderIntent.id == order_id).with_for_update(skip_locked=True))
        if intent is not None:
            return db.get(Order, order_id) or intent
        return None

    def _step(self, db: Session, order: Order | OrderIntent) -> bool:
        if order.abort_requested:
            self._accept_terminal(order, self.inventory.release(order))
            return False
        if order.prepared:
            self._confirm(order)
            return False
        try:
            reservation = self.inventory.reserve(order)
        except InventoryConflict:
            order.abort_requested = True
            order.failure = "INVENTARIO"
            return True
        if reservation.estado in TERMINAL_RESERVATIONS:
            self._accept_terminal(order, reservation)
            return False
        if reservation.estado != ReservationState.HELD:
            raise DependencyError(502, "Estado inesperado de reserva")
        self._prepare(db, order, reservation)
        return True

    @staticmethod
    def _prepare(db: Session, intent: OrderIntent, reservation: Reservation) -> None:
        total = sum(
            (line_total(item.precio_unitario, item.cantidad) for item in reservation.items), Decimal("0.00"),
        )
        order = persist_snapshot(db, intent, reservation)
        if not order.prepared or order.total != total:
            raise SQLAlchemyError("El total persistido no coincide con la reserva")

    def _confirm(self, order: Order) -> None:
        reservation = self.inventory.status(order)
        if reservation is None:
            raise DependencyError(502, "No se puede verificar la reserva")
        if reservation.estado == ReservationState.HELD:
            try:
                reservation = self.inventory.confirm(order)
            except DependencyError:
                # Una respuesta perdida puede corresponder a una confirmación persistida.
                reservation = self.inventory.status(order)
                if reservation is None or reservation.estado == ReservationState.HELD:
                    raise
        self._accept_terminal(order, reservation)

    @staticmethod
    def _accept_terminal(order: Order | OrderIntent, reservation: Reservation) -> None:
        if reservation.estado == ReservationState.CONFIRMED and order.prepared:
            order.estado = OrderState.CONFIRMED
            order.failure = None
            return
        if reservation.estado in TERMINAL_RESERVATIONS:
            order.estado = OrderState.FAILED
            order.failure = order.failure or "RESERVA_CERRADA"
            return
        raise DependencyError(502, "No se puede verificar el cierre de la reserva")

    @staticmethod
    def _retry(order: Order | OrderIntent, now: datetime, error: DependencyError) -> None:
        order.attempts = min(order.attempts + 1, MAX_ATTEMPTS)
        if order.attempts == MAX_ATTEMPTS and not order.abort_requested:
            order.abort_requested = True
            order.failure = "DEPENDENCIA"
        delay = min(2 ** order.attempts, 30)
        if order.abort_requested:
            delay = max(delay, 5)
        order.next_attempt_at = now + timedelta(seconds=delay)
        LOG.warning(
            "order_retry order_id=%s request_id=%s upstream_status=%s attempt=%s compensating=%s",
            order.id, order.request_id, error.status, order.attempts, order.abort_requested,
        )

    def _abort_unprepared(self, order_id: UUID) -> None:
        try:
            with self.sessions.begin() as db:
                order = self._lock_request(db, order_id)
                # Si un commit ambiguo ya guardó los detalles, se continúa hacia confirmación.
                if order is None or order.prepared or order.estado != OrderState.PENDING:
                    return
                order.abort_requested = True
                order.failure = "PERSISTENCIA"
                order.next_attempt_at = datetime.now(timezone.utc)
        except SQLAlchemyError:
            LOG.error("order_compensation_write_failed order_id=%s", order_id)
            return
        self.advance(order_id)

    def reconcile(self) -> None:
        due_at = func.now()
        awaiting_inventory = unmaterialized_intents().with_only_columns(OrderIntent.id, OrderIntent.next_attempt_at).where(
            OrderIntent.estado == OrderState.PENDING, OrderIntent.next_attempt_at <= due_at,
        )
        awaiting_confirmation = select(Order.id, Order.next_attempt_at).where(
            Order.estado == OrderState.PENDING, Order.next_attempt_at <= due_at,
        )
        due_orders = union_all(awaiting_inventory, awaiting_confirmation).subquery()
        with self.sessions() as db:
            due = list(db.scalars(select(due_orders.c.id).order_by(due_orders.c.next_attempt_at, due_orders.c.id).limit(32)))
        for order_id in due:
            self.advance(order_id)

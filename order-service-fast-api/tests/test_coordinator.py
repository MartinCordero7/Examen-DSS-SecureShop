from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import UUID, uuid4

import pytest
from sqlalchemy.exc import SQLAlchemyError

from app.clients import DependencyError, InventoryConflict
from app.coordinator import MAX_ATTEMPTS, OrderCoordinator
from app.domain import OrderState, ReservationState
from app.models import Order, OrderItem
from app.repository import WRITE_ORDER
from app.schemas import Reservation, ReservationItem


class Sessions:
    def __init__(self, order):
        self.order = order
        self.fail_details_once = False

    @contextmanager
    def begin(self):
        original = self.order.__dict__.copy()
        try:
            yield self
        except BaseException:
            self.order.__dict__.clear()
            self.order.__dict__.update(original)
            raise

    def scalar(self, _statement):
        return self.order

    def get(self, _model, _order_id):
        return self.order if self.order.prepared else None

    def get_one(self, _model, _order_id):
        return self.order

    def execute(self, statement, parameters):
        assert statement is WRITE_ORDER and parameters["order_id"] == self.order.id
        lines = parameters["snapshot"]
        if lines is None:
            return SimpleNamespace(one=lambda: (self.order.id, True))
        self.order.items = [
            OrderItem(
                product_id=UUID(line["product_id"]), product_name=line["product_name"],
                cantidad=line["cantidad"], precio_unitario=Decimal(line["precio_unitario"]),
                subtotal=Decimal(line["precio_unitario"]) * line["cantidad"],
            )
            for line in lines
        ]
        self.order.total = sum(line.subtotal for line in self.order.items)
        self.order.prepared = True
        self.order.attempts = 0
        return SimpleNamespace(one=lambda: (self.order.id, False))

    def flush(self):
        if self.fail_details_once and self.order.prepared:
            self.fail_details_once = False
            raise SQLAlchemyError("persistencia indisponible")


@pytest.fixture
def scenario():
    order_id, product_id = uuid4(), uuid4()
    order = Order(
        id=order_id, estado=OrderState.PENDING, prepared=False, abort_requested=False, total=Decimal("0"),
        attempts=0, next_attempt_at=datetime.now(timezone.utc) - timedelta(seconds=1),
        requested_items=[{"product_id": str(product_id), "cantidad": 3}], request_id="test",
    )
    line = ReservationItem(
        product_id=product_id, product_name="Producto histórico", cantidad=3, precio_unitario=Decimal("3.21"),
    )
    hold = Reservation(id=order_id, estado=ReservationState.HELD, items=[line], expires_at=datetime.now(timezone.utc))
    inventory = Mock()
    inventory.reserve.return_value = hold
    inventory.status.return_value = hold
    inventory.confirm.return_value = hold.model_copy(update={"estado": ReservationState.CONFIRMED})
    inventory.release.return_value = hold.model_copy(update={"estado": ReservationState.RELEASED})
    sessions = Sessions(order)
    return SimpleNamespace(order=order, inventory=inventory, sessions=sessions, hold=hold)


def test_prepare_then_confirm(scenario):
    def confirm(prepared):
        assert prepared.prepared
        assert prepared.total == Decimal("9.63")
        return scenario.hold.model_copy(update={"estado": ReservationState.CONFIRMED})

    scenario.inventory.confirm.side_effect = confirm
    OrderCoordinator(scenario.sessions, scenario.inventory).advance(scenario.order.id)
    assert scenario.order.estado == OrderState.CONFIRMED
    assert scenario.order.items[0].product_name == "Producto histórico"
    scenario.inventory.release.assert_not_called()


def test_timeout_after_remote_confirmation_is_resolved_by_status(scenario):
    confirmed = scenario.hold.model_copy(update={"estado": ReservationState.CONFIRMED})
    scenario.inventory.status.side_effect = [scenario.hold, confirmed]
    scenario.inventory.confirm.side_effect = DependencyError(503, "timeout")
    OrderCoordinator(scenario.sessions, scenario.inventory).advance(scenario.order.id)
    assert scenario.order.estado == OrderState.CONFIRMED
    assert scenario.inventory.status.call_count == 2
    scenario.inventory.release.assert_not_called()


def test_failure_writing_details_releases_and_never_confirms(scenario):
    scenario.sessions.fail_details_once = True
    OrderCoordinator(scenario.sessions, scenario.inventory).advance(scenario.order.id)
    assert scenario.order.estado == OrderState.FAILED
    assert scenario.order.failure == "PERSISTENCIA"
    scenario.inventory.release.assert_called_once()
    scenario.inventory.confirm.assert_not_called()


def test_inventory_rejection_creates_terminal_failure(scenario):
    scenario.inventory.reserve.side_effect = InventoryConflict
    OrderCoordinator(scenario.sessions, scenario.inventory).advance(scenario.order.id)
    assert scenario.order.estado == OrderState.FAILED
    assert scenario.order.failure == "INVENTARIO"


def test_retry_then_new_coordinator_recovers_prepared_order(scenario):
    scenario.inventory.confirm.side_effect = DependencyError(503, "timeout")
    OrderCoordinator(scenario.sessions, scenario.inventory).advance(scenario.order.id)
    assert scenario.order.prepared and scenario.order.estado == OrderState.PENDING
    scenario.order.next_attempt_at = datetime.now(timezone.utc) - timedelta(seconds=1)
    scenario.inventory.confirm.side_effect = None
    OrderCoordinator(scenario.sessions, scenario.inventory).advance(scenario.order.id)
    scenario.inventory.reserve.assert_called_once()
    assert scenario.order.estado == OrderState.CONFIRMED


def test_bounded_mutation_retries_switch_to_release_without_guessing(scenario):
    scenario.inventory.reserve.side_effect = DependencyError(503, "inventario temporalmente caído")
    coordinator = OrderCoordinator(scenario.sessions, scenario.inventory)
    for _ in range(MAX_ATTEMPTS):
        scenario.order.next_attempt_at = datetime.now(timezone.utc) - timedelta(seconds=1)
        coordinator.advance(scenario.order.id)
    assert scenario.order.estado == OrderState.PENDING and scenario.order.abort_requested
    scenario.order.next_attempt_at = datetime.now(timezone.utc) - timedelta(seconds=1)
    coordinator.advance(scenario.order.id)
    assert scenario.order.estado == OrderState.FAILED
    assert scenario.inventory.reserve.call_count == MAX_ATTEMPTS
    scenario.inventory.release.assert_called_once()

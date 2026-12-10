from decimal import Decimal
from enum import StrEnum
from uuid import UUID

GLOBAL_READ = {"ADMIN", "OPERADOR"}
ORDER_ROLES = GLOBAL_READ | {"CLIENTE"}


class OrderState(StrEnum):
    PENDING = "PENDIENTE"
    CONFIRMED = "CONFIRMADA"
    FAILED = "FALLIDA"


class ReservationState(StrEnum):
    HELD = "RESERVADA"
    CONFIRMED = "CONFIRMADA"
    RELEASED = "LIBERADA"
    EXPIRED = "EXPIRADA"


def canonical_items(items: list[tuple[UUID, int]]) -> list[dict]:
    return [
        {"product_id": str(product_id), "cantidad": quantity}
        for product_id, quantity in sorted(items)
    ]


def line_total(price: Decimal, quantity: int) -> Decimal:
    return (price * quantity).quantize(Decimal("0.01"))


def read_owner(current: UUID, roles: list[str], requested: UUID | None = None) -> UUID | None:
    if GLOBAL_READ.intersection(roles):
        return requested
    if "CLIENTE" not in roles or (requested is not None and requested != current):
        raise PermissionError
    return current

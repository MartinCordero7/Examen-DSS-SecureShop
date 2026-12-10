from __future__ import annotations

from typing import TYPE_CHECKING

import httpx
from pydantic import ValidationError

from app.domain import OrderState, ReservationState, canonical_items
from app.models import Order
from app.schemas import Identity, Reservation

if TYPE_CHECKING:
    from app.config import Settings

RESERVATIONS = "/internal/v1/stock/reservations"


class DependencyError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status


class InventoryConflict(Exception):
    pass


def checked_identity(client: httpx.Client, token: str, request_id: str, service_credential: str) -> Identity:
    try:
        response = client.get("/api/v1/auth/internal/me", headers={
            "Authorization": f"Bearer {token}", "X-Request-Id": request_id,
            "X-Service-Credential": service_credential,
        })
    except httpx.RequestError:
        raise DependencyError(503, "Servicio de identidad no disponible") from None
    match response.status_code:
        case 401:
            raise DependencyError(401, "Token inválido o sesión expirada")
        case 403:
            raise DependencyError(403, "Acceso denegado")
        case 200:
            try:
                return Identity.model_validate_json(response.content)
            except ValidationError:
                pass
        case code if code == 429 or code >= 500:
            raise DependencyError(503, "Servicio de identidad no disponible")
    raise DependencyError(502, "Respuesta inválida del servicio de identidad")


class InventoryClient:
    def __init__(self, client: httpx.Client, settings: Settings):
        self.client = client
        self.tokens = {
            "reserve": settings.ORDER_RESERVE_TOKEN,
            "confirm": settings.ORDER_CONFIRM_TOKEN,
            "release": settings.ORDER_RELEASE_TOKEN,
        }

    def reserve(self, order: Order) -> Reservation:
        return self._request(
            order, "reserve", "POST", RESERVATIONS,
            {"reservation_id": str(order.id), "items": order.requested_items},
        )

    def status(self, order: Order) -> Reservation | None:
        return self._request(order, "reserve", "GET", f"{RESERVATIONS}/{order.id}")

    def confirm(self, order: Order) -> Reservation:
        return self._request(order, "confirm", "POST", f"{RESERVATIONS}/{order.id}/confirm")

    def release(self, order: Order) -> Reservation:
        return self._request(order, "release", "POST", f"{RESERVATIONS}/{order.id}/release")

    def _request(
        self, order: Order, scope: str, method: str, path: str, payload: dict | None = None,
    ) -> Reservation | None:
        try:
            response = self.client.request(method, path, json=payload, headers={
                "X-Service-Credential": self.tokens[scope].get_secret_value(),
                "X-Request-Id": order.request_id,
            })
        except httpx.RequestError:
            raise DependencyError(503, "Servicio de inventario no disponible") from None
        if response.status_code == 404 and method == "GET":
            return None
        if response.status_code == 409 and scope == "reserve" and method == "POST":
            raise InventoryConflict
        if response.status_code == 429 or response.status_code >= 500:
            raise DependencyError(503, "Servicio de inventario no disponible")
        if response.status_code == 200:
            try:
                reservation = Reservation.model_validate_json(response.content)
                if reservation.id == order.id and self._valid_items(order, reservation):
                    return reservation
            except ValidationError:
                pass
        raise DependencyError(502, "Respuesta inválida del servicio de inventario")

    @staticmethod
    def _valid_items(order: Order, reservation: Reservation) -> bool:
        if reservation.estado in {ReservationState.RELEASED, ReservationState.EXPIRED}:
            return True
        received = canonical_items([(item.product_id, item.cantidad) for item in reservation.items])
        if received != order.requested_items:
            return False
        if order.prepared:
            snapshot = [(item.product_id, item.product_name, item.precio_unitario) for item in order.items]
            return sorted(snapshot) == sorted(
                (item.product_id, item.product_name, item.precio_unitario) for item in reservation.items
            )
        return order.estado == OrderState.PENDING

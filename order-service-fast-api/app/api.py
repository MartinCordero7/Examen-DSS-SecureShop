from typing import Annotated
from uuid import UUID

import httpx
from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.clients import checked_identity
from app.domain import ORDER_ROLES, OrderState, read_owner
from app.models import Order
from app.repository import IdempotencyConflict, list_orders, obtain_order, scoped_orders
from app.schemas import Identity, OrderCreate, OrderFilters, OrderRead, OwnOrderFilters

router = APIRouter(prefix="/api/v1/orders")
bearer = HTTPBearer(auto_error=False)


def order_user(
    request: Request, credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> Identity:
    if credentials is None or len(credentials.credentials) > 4096:
        raise HTTPException(401, "Se requiere un token de acceso", headers={"WWW-Authenticate": "Bearer"})
    client: httpx.Client = request.app.state.user_client
    identity = checked_identity(client, credentials.credentials, request.state.request_id,
                                request.app.state.identity_credential)
    request.state.audit_actor = str(identity.userId)
    identity.roles = [role.strip().upper() for role in identity.roles]
    if not ORDER_ROLES.intersection(identity.roles):
        raise HTTPException(403, "Permisos insuficientes")
    return identity


def order_db(request: Request):
    with request.app.state.sessions() as db:
        yield db


User = Annotated[Identity, Depends(order_user)]
Database = Annotated[Session, Depends(order_db)]


@router.post("", status_code=201, response_model=OrderRead, responses={202: {"model": OrderRead}})
def create_order(
    data: OrderCreate, user: User, request: Request, response: Response, db: Database,
    key: Annotated[str, Header(alias="Idempotency-Key", min_length=1, max_length=128, pattern=r"^[A-Za-z0-9._:-]+$")],
):
    if len(request.headers.getlist("idempotency-key")) != 1:
        raise HTTPException(400, "Idempotency-Key debe aparecer una sola vez")
    items = data.canonical()
    try:
        with db.begin():
            order, created = obtain_order(db, user.userId, key, items, request.state.request_id)
            order_id = order.id
    except IdempotencyConflict:
        raise HTTPException(409, "La clave de idempotencia pertenece a otra solicitud") from None
    request.app.state.coordinator.advance(order_id, new_order=created)
    order = db.get(Order, order_id, populate_existing=True)
    location = f"/api/v1/orders/{order_id}"
    if order.estado == OrderState.FAILED:
        code = {"PERSISTENCIA": 503, "DEPENDENCIA": 503}.get(order.failure, 409)
        raise HTTPException(code, "La orden no pudo confirmarse", headers={"Location": location})
    response.headers["Location"] = location
    if order.estado == OrderState.PENDING:
        response.status_code = 202
        response.headers["Retry-After"] = "3"
    return order


@router.get("", response_model=list[OrderRead])
def all_orders(user: User, db: Database, filters: Annotated[OrderFilters, Query()]):
    try:
        owner = read_owner(user.userId, user.roles, filters.user_id)
    except PermissionError:
        raise HTTPException(403, "El usuario solicitado queda fuera del alcance") from None
    return list_orders(db, owner, filters)


@router.get("/me", response_model=list[OrderRead])
def own_orders(user: User, db: Database, filters: Annotated[OwnOrderFilters, Query()]):
    return list_orders(db, user.userId, filters)


@router.get("/{order_id}", response_model=OrderRead)
def get_order(order_id: UUID, user: User, db: Database):
    order = db.scalar(scoped_orders(read_owner(user.userId, user.roles)).where(Order.id == order_id))
    if order is None:
        raise HTTPException(404, "Orden no encontrada")
    return order

from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, StrictInt, field_validator, model_validator

from app.domain import OrderState, ReservationState, canonical_items


class ItemCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    product_id: UUID
    cantidad: StrictInt = Field(ge=1, le=1000)


class OrderCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[ItemCreate] = Field(min_length=1, max_length=50)

    @model_validator(mode="after")
    def unique_products(self):
        if len({item.product_id for item in self.items}) != len(self.items):
            raise ValueError("Los productos no se pueden repetir")
        return self

    def canonical(self) -> list[dict]:
        return canonical_items([(item.product_id, item.cantidad) for item in self.items])


class OrderFilters(BaseModel):
    model_config = ConfigDict(extra="forbid")

    estado: OrderState | None = None
    desde: AwareDatetime | None = None
    hasta: AwareDatetime | None = None
    user_id: UUID | None = None
    offset: int = Field(default=0, ge=0, le=100_000)
    limit: int = Field(default=20, ge=1, le=100)

    @model_validator(mode="after")
    def valid_range(self):
        if self.desde is not None and self.hasta is not None and self.desde >= self.hasta:
            raise ValueError("desde debe ser anterior a hasta")
        return self


class OwnOrderFilters(OrderFilters):
    user_id: None = Field(default=None, exclude=True)


class Identity(BaseModel):
    model_config = ConfigDict(extra="forbid")

    userId: UUID
    username: str = Field(min_length=1, max_length=50)
    email: str = Field(min_length=1, max_length=150)
    roles: list[str] = Field(max_length=100)


class ReservationItem(ItemCreate):
    product_name: str = Field(min_length=1, max_length=150)
    precio_unitario: Decimal = Field(ge=0, max_digits=10, decimal_places=2)

    @field_validator("precio_unitario", mode="before")
    @classmethod
    def require_decimal_string(cls, value):
        if not isinstance(value, (str, Decimal)):
            raise ValueError("El precio debe ser decimal")
        return value


class Reservation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: UUID
    estado: ReservationState
    expires_at: AwareDatetime
    items: list[ReservationItem] = Field(max_length=50)


class ItemRead(ReservationItem):
    model_config = ConfigDict(from_attributes=True, extra="forbid")

    id: UUID
    subtotal: Decimal


class OrderRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    user_id: UUID
    estado: OrderState
    total: Decimal
    fecha_creacion: datetime
    fecha_actualizacion: datetime
    items: list[ItemRead]

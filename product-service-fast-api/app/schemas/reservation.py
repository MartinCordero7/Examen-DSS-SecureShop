from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StrictInt, model_validator

from app.models.reservation import ReservationState


class StockLine(BaseModel):
    model_config = ConfigDict(extra="forbid")

    product_id: UUID
    cantidad: StrictInt = Field(ge=1, le=1000)


class StockRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reservation_id: UUID
    items: list[StockLine] = Field(min_length=1, max_length=50)

    @model_validator(mode="after")
    def unique_products(self):
        if len({item.product_id for item in self.items}) != len(self.items):
            raise ValueError("Los productos no se pueden repetir")
        return self


class Snapshot(StockLine):
    model_config = ConfigDict(from_attributes=True, extra="forbid")

    product_name: str
    precio_unitario: Decimal


class ReservationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    estado: ReservationState
    expires_at: datetime
    items: list[Snapshot]


class OrderData(BaseModel):
    id: UUID
    nombre: str
    precio_venta: Decimal
    stock_disponible: int
    estado: bool

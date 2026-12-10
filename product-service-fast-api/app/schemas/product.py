from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class ProductBase(BaseModel):
    sku: str = Field(min_length=2, max_length=50)
    nombre: str = Field(min_length=2, max_length=150)
    descripcion: str | None = Field(default=None, max_length=1000)
    marca: str | None = Field(default=None, max_length=100)
    precio_venta: Decimal = Field(ge=0, max_digits=10, decimal_places=2)
    stock: int = Field(ge=0, le=2_147_483_647)
    stock_minimo: int = Field(ge=0, le=2_147_483_647)
    estado: bool = True


class ProductCreate(ProductBase):
    model_config = ConfigDict(extra="forbid")
    precio_venta: Decimal = Field(gt=0, max_digits=10, decimal_places=2)


class ProductUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    sku: str | None = Field(default=None, min_length=2, max_length=50)
    nombre: str | None = Field(default=None, min_length=2, max_length=150)
    descripcion: str | None = Field(default=None, max_length=1000)
    marca: str | None = Field(default=None, max_length=100)
    precio_venta: Decimal | None = Field(default=None, gt=0, max_digits=10, decimal_places=2)
    stock: int | None = Field(default=None, ge=0, le=2_147_483_647)
    stock_minimo: int | None = Field(default=None, ge=0, le=2_147_483_647)
    estado: bool | None = None


class ProductRead(ProductBase):
    id: UUID
    stock_disponible: int
    fecha_creacion: datetime
    fecha_actualizacion: datetime
    fecha_eliminacion: datetime | None = None

    model_config = ConfigDict(from_attributes=True)

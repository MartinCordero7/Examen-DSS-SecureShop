from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from uuid import UUID

from sqlalchemy import CheckConstraint, DateTime, Enum, ForeignKey, Index, Integer, Numeric, String, Uuid, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base_class import Base


class ReservationState(StrEnum):
    HELD = "RESERVADA"
    CONFIRMED = "CONFIRMADA"
    RELEASED = "LIBERADA"
    EXPIRED = "EXPIRADA"


class Reservation(Base):
    __tablename__ = "stock_reservations"
    __table_args__ = (
        Index("ix_reservations_expiry", "expires_at", "id", postgresql_where=text("estado = 'RESERVADA'")),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    estado: Mapped[ReservationState] = mapped_column(
        Enum(ReservationState, name="reservation_state", values_callable=lambda states: [state.value for state in states])
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    items: Mapped[list["ReservationItem"]] = relationship(
        lazy="selectin", order_by="ReservationItem.product_id",
    )


class ReservationItem(Base):
    __tablename__ = "stock_reservation_items"
    __table_args__ = (
        CheckConstraint("cantidad BETWEEN 1 AND 1000", name="ck_reservation_item_quantity"),
        CheckConstraint("precio_unitario >= 0", name="ck_reservation_item_price"),
    )

    reservation_id: Mapped[UUID] = mapped_column(Uuid, ForeignKey("stock_reservations.id"), primary_key=True)
    product_id: Mapped[UUID] = mapped_column(Uuid, ForeignKey("products.id"), primary_key=True)
    product_name: Mapped[str] = mapped_column(String(150))
    cantidad: Mapped[int] = mapped_column(Integer)
    precio_unitario: Mapped[Decimal] = mapped_column(Numeric(10, 2))

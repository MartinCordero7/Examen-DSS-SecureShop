from datetime import datetime
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import (
    Boolean, CheckConstraint, DateTime, Enum, ForeignKey, Index, Integer,
    Numeric, String, UniqueConstraint, Uuid, func, text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

from app.domain import OrderState


class Base(DeclarativeBase):
    pass


class Order(Base):
    __tablename__ = "orders"
    __table_args__ = (
        UniqueConstraint("user_id", "idempotency_key", name="uq_orders_user_key"),
        CheckConstraint("total >= 0 AND attempts >= 0", name="ck_orders_amount_attempts"),
        CheckConstraint("estado <> 'CONFIRMADA' OR prepared", name="ck_orders_confirmed_prepared"),
        Index("ix_orders_owner_date", "user_id", "fecha_creacion", "id"),
        Index("ix_orders_date", "fecha_creacion", "id"),
        Index("ix_orders_state_date", "estado", "fecha_creacion", "id"),
        Index("ix_orders_pending", "next_attempt_at", "id", postgresql_where=text("estado = 'PENDIENTE'")),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    estado: Mapped[OrderState] = mapped_column(
        Enum(OrderState, name="order_state", values_callable=lambda states: [state.value for state in states]),
        default=OrderState.PENDING,
    )
    total: Mapped[Decimal] = mapped_column(Numeric(18, 2), default=Decimal("0.00"))
    idempotency_key: Mapped[str] = mapped_column(String(128))
    requested_items: Mapped[list[dict]] = mapped_column(JSONB)
    request_id: Mapped[str] = mapped_column(String(64))
    prepared: Mapped[bool] = mapped_column(Boolean, default=False)
    abort_requested: Mapped[bool] = mapped_column(Boolean, default=False)
    failure: Mapped[str | None] = mapped_column(String(30))
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    next_attempt_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    fecha_creacion: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    fecha_actualizacion: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(),
    )
    items: Mapped[list["OrderItem"]] = relationship(
        back_populates="order", lazy="selectin", order_by="OrderItem.product_id",
    )


class OrderItem(Base):
    __tablename__ = "order_items"
    __table_args__ = (
        UniqueConstraint("order_id", "product_id", name="uq_order_items_product"),
        CheckConstraint("cantidad BETWEEN 1 AND 1000", name="ck_order_items_quantity"),
        CheckConstraint("precio_unitario >= 0 AND subtotal = precio_unitario * cantidad", name="ck_order_items_amounts"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    order_id: Mapped[UUID] = mapped_column(Uuid, ForeignKey("orders.id", ondelete="CASCADE"))
    product_id: Mapped[UUID] = mapped_column(Uuid)
    product_name: Mapped[str] = mapped_column(String(150))
    cantidad: Mapped[int] = mapped_column(Integer)
    precio_unitario: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    subtotal: Mapped[Decimal] = mapped_column(Numeric(18, 2))
    order: Mapped[Order] = relationship(back_populates="items")


class OrderIntent(Base):
    __tablename__ = "order_intents"
    __table_args__ = (UniqueConstraint("user_id", "idempotency_key"),)

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    user_id: Mapped[UUID] = mapped_column(Uuid)
    idempotency_key: Mapped[str] = mapped_column(String(128))
    requested_items: Mapped[list[dict]] = mapped_column(JSONB)
    request_id: Mapped[str] = mapped_column(String(64))
    estado: Mapped[OrderState] = mapped_column(Order.__table__.c.estado.type)
    materialized: Mapped[bool] = mapped_column(Boolean)
    abort_requested: Mapped[bool] = mapped_column(Boolean)
    failure: Mapped[str | None] = mapped_column(String(30))
    attempts: Mapped[int] = mapped_column(Integer)
    next_attempt_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    fecha_creacion: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    fecha_actualizacion: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(),
    )

    prepared = False
    total = Decimal("0.00")
    items = ()

from datetime import datetime, timezone
from decimal import Decimal
from uuid import UUID

from sqlalchemy import Uuid, bindparam, select, text
from sqlalchemy.orm import Session

from app.models.product import Product
from app.models.audit import ProductAudit
from app.schemas.product import ProductCreate, ProductUpdate


def create_product(db: Session, obj_in: ProductCreate) -> Product:
    db_obj = Product(**obj_in.model_dump())
    db.add(db_obj)
    db.commit()
    db.refresh(db_obj)
    return db_obj


READ_ORDER_PRODUCT = text("CALL public.sp_validar_producto(:product_id, NULL)").bindparams(
    bindparam("product_id", type_=Uuid()),
)


def read_order_product(db: Session, product_id: UUID) -> dict | None:
    return db.execute(READ_ORDER_PRODUCT, {"product_id": product_id}).scalar_one()


def get_product(db: Session, product_id: UUID, *, active_only=False, lock=False):
    stmt = select(Product).where(
        Product.id == product_id,
        Product.fecha_eliminacion.is_(None),
    )
    if active_only:
        stmt = stmt.where(Product.estado.is_(True))
    if lock:
        stmt = stmt.with_for_update()
    return db.scalar(stmt)


def get_products(db: Session, skip: int = 0, limit: int = 20, *, active_only=False):
    stmt = (
        select(Product)
        .where(Product.fecha_eliminacion.is_(None))
        .offset(skip)
        .limit(limit)
        .order_by(Product.nombre.asc(), Product.id)
    )
    if active_only:
        stmt = stmt.where(Product.estado.is_(True))
    return db.scalars(stmt).all()


def audit_value(value):
    return str(value) if isinstance(value, Decimal) else value


def update_product(db: Session, db_obj: Product, obj_in: ProductUpdate, actor: UUID, request_id: str) -> Product:
    update_data = obj_in.model_dump(exclude_unset=True)
    previous, current = {}, {}
    for field, value in update_data.items():
        prior = getattr(db_obj, field)
        if prior == value:
            continue
        previous[field], current[field] = audit_value(prior), audit_value(value)
        setattr(db_obj, field, value)
    if current:
        db.add(ProductAudit(
            product_id=db_obj.id, actor_id=actor, request_id=request_id,
            fields_before=previous, fields_after=current,
        ))

    db.commit()
    db.refresh(db_obj)
    return db_obj


def delete_product(db: Session, db_obj: Product) -> Product:
    db_obj.estado = False
    db_obj.fecha_eliminacion = datetime.now(timezone.utc)
    db.commit()
    db.refresh(db_obj)
    return db_obj

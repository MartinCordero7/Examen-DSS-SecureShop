from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.models.category import Category
from app.models.product import Product
from app.models.product_category import ProductCategory
from app.schemas.product_category import ProductCategoryCreate, ProductCategoryUpdate


def visible_relationships():
    return select(ProductCategory).options(
        joinedload(ProductCategory.product.and_(Product.fecha_eliminacion.is_(None))),
        joinedload(ProductCategory.category.and_(Category.fecha_eliminacion.is_(None))),
    )


def create_product_category(db: Session, obj_in: ProductCategoryCreate) -> ProductCategory:
    db_obj = ProductCategory(**obj_in.model_dump())
    db.add(db_obj)
    db.commit()
    db.refresh(db_obj)
    return db_obj


def get_product_category(db: Session, relation_id):
    stmt = (
        visible_relationships()
        .where(ProductCategory.id == relation_id)
    )
    return db.scalar(stmt)


def get_product_categories(db: Session, skip: int = 0, limit: int = 20):
    stmt = (
        visible_relationships()
        .offset(skip)
        .limit(limit)
        .order_by(ProductCategory.fecha_creacion.desc(), ProductCategory.id)
    )
    return db.scalars(stmt).all()


def get_categories_by_product(db: Session, product_id, skip: int = 0, limit: int = 20):
    stmt = (
        visible_relationships()
        .where(ProductCategory.product_id == product_id)
        .order_by(ProductCategory.fecha_creacion.desc(), ProductCategory.id)
        .offset(skip).limit(limit)
    )
    return db.scalars(stmt).all()


def get_products_by_category(db: Session, category_id, skip: int = 0, limit: int = 20):
    stmt = (
        visible_relationships()
        .where(ProductCategory.category_id == category_id)
        .order_by(ProductCategory.fecha_creacion.desc(), ProductCategory.id)
        .offset(skip).limit(limit)
    )
    return db.scalars(stmt).all()


def update_product_category(
    db: Session,
    db_obj: ProductCategory,
    obj_in: ProductCategoryUpdate,
) -> ProductCategory:
    update_data = obj_in.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(db_obj, field, value)

    db.commit()
    db.refresh(db_obj)
    return db_obj


def delete_product_category(db: Session, db_obj: ProductCategory) -> None:
    db.delete(db_obj)
    db.commit()

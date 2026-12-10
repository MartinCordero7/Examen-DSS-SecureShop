"""Add fictional catalog fixtures while preserving existing catalog and inventory."""
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from app.db.session import SessionLocal
from app.models.category import Category
from app.models.product import Product
from app.models.product_category import ProductCategory


def seed() -> None:
    with SessionLocal.begin() as db:
        for code, label, products in (
            ("SS-DEMO-TALLER", "Taller de demostración", (
                ("SS-DEMO-KIT", "Kit de prueba O'Connor", Decimal("11.25"), 500),
                ("SS-DEMO-MED", "Medidor ficticio", Decimal("19.95"), 300),
            )),
            ("SS-DEMO-OFICINA", "Oficina de demostración", (
                ("SS-DEMO-CUA", "Cuaderno ficticio", Decimal("3.29"), 700),
            )),
        ):
            category_id = db.scalar(
                insert(Category).values(codigo=code, nombre=label)
                .on_conflict_do_nothing(index_elements=[Category.codigo]).returning(Category.id)
            )
            if category_id is None:
                category_id = db.scalar(select(Category.id).where(Category.codigo == code))
            for sku, name, price, stock in products:
                product_id = db.scalar(
                    insert(Product).values(sku=sku, nombre=name, precio_venta=price, stock=stock, stock_minimo=0)
                    .on_conflict_do_nothing(index_elements=[Product.sku]).returning(Product.id)
                )
                if product_id is not None:
                    db.execute(
                        insert(ProductCategory).values(product_id=product_id, category_id=category_id)
                        .on_conflict_do_nothing(constraint="uq_product_category")
                    )


if __name__ == "__main__":
    seed()

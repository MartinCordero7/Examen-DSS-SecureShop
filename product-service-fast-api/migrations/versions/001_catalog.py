"""Esquema inicial compatible con el catálogo anterior."""
from alembic import op

revision = "001_catalog"
down_revision = None


def upgrade():
    op.execute("""
        CREATE TABLE products (
            id uuid PRIMARY KEY, sku varchar(50) NOT NULL, nombre varchar(150) NOT NULL,
            descripcion text, marca varchar(100), precio_venta numeric(10,2) NOT NULL,
            stock integer NOT NULL, stock_minimo integer NOT NULL, estado boolean NOT NULL,
            fecha_creacion timestamptz NOT NULL DEFAULT now(),
            fecha_actualizacion timestamptz NOT NULL DEFAULT now(), fecha_eliminacion timestamptz,
            CONSTRAINT chk_product_precio_venta CHECK (precio_venta >= 0),
            CONSTRAINT chk_product_stock CHECK (stock >= 0),
            CONSTRAINT chk_product_stock_minimo CHECK (stock_minimo >= 0)
        )
    """)
    op.execute("CREATE UNIQUE INDEX ix_products_sku ON products (sku)")
    op.execute("""
        CREATE TABLE categories (
            id uuid PRIMARY KEY, codigo varchar(50) NOT NULL, nombre varchar(150) NOT NULL,
            descripcion text, estado boolean NOT NULL, fecha_creacion timestamptz NOT NULL DEFAULT now(),
            fecha_actualizacion timestamptz NOT NULL DEFAULT now(), fecha_eliminacion timestamptz
        )
    """)
    op.execute("CREATE UNIQUE INDEX ix_categories_codigo ON categories (codigo)")
    op.execute("""
        CREATE TABLE product_categories (
            id uuid PRIMARY KEY,
            product_id uuid NOT NULL REFERENCES products(id) ON DELETE CASCADE,
            category_id uuid NOT NULL REFERENCES categories(id) ON DELETE CASCADE,
            estado boolean NOT NULL, fecha_creacion timestamptz NOT NULL DEFAULT now(),
            fecha_actualizacion timestamptz NOT NULL DEFAULT now(),
            CONSTRAINT uq_product_category UNIQUE (product_id, category_id)
        )
    """)
    op.execute("CREATE INDEX ix_product_categories_product_id ON product_categories (product_id)")
    op.execute("CREATE INDEX ix_product_categories_category_id ON product_categories (category_id)")


def downgrade():
    raise RuntimeError("La reversión del esquema inicial requiere restaurar una copia verificada")

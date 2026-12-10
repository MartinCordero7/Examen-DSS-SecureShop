"""Reservas de stock y privilegios de ejecución."""
from alembic import op

revision = "002_reservations"
down_revision = "001_catalog"


def upgrade():
    op.execute("ALTER TABLE products ADD COLUMN stock_reserved integer NOT NULL DEFAULT 0")
    op.execute("""
        ALTER TABLE products ADD CONSTRAINT chk_product_reserved
        CHECK (stock_reserved >= 0 AND stock_reserved <= stock)
    """)
    op.execute("CREATE TYPE reservation_state AS ENUM ('RESERVADA', 'CONFIRMADA', 'LIBERADA', 'EXPIRADA')")
    op.execute("""
        CREATE TABLE stock_reservations (
            id uuid PRIMARY KEY, estado reservation_state NOT NULL, expires_at timestamptz NOT NULL
        )
    """)
    op.execute("""
        CREATE INDEX ix_reservations_expiry ON stock_reservations (expires_at, id) WHERE estado = 'RESERVADA'
    """)
    op.execute("""
        CREATE TABLE stock_reservation_items (
            reservation_id uuid NOT NULL REFERENCES stock_reservations(id),
            product_id uuid NOT NULL REFERENCES products(id), product_name varchar(150) NOT NULL,
            cantidad integer NOT NULL, precio_unitario numeric(10,2) NOT NULL,
            PRIMARY KEY (reservation_id, product_id),
            CONSTRAINT ck_reservation_item_quantity CHECK (cantidad BETWEEN 1 AND 1000),
            CONSTRAINT ck_reservation_item_price CHECK (precio_unitario >= 0)
        )
    """)
    op.execute("""
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'products_app') THEN
                GRANT SELECT, INSERT, UPDATE ON products, categories, product_categories TO products_app;
                GRANT SELECT, INSERT ON stock_reservations TO products_app;
                GRANT UPDATE (estado, expires_at) ON stock_reservations TO products_app;
                GRANT DELETE ON product_categories TO products_app;
                GRANT SELECT, INSERT ON stock_reservation_items TO products_app;
            END IF;
        END
        $$
    """)


def downgrade():
    raise RuntimeError("La reversión requiere preservar reservas y restaurar una copia verificada")

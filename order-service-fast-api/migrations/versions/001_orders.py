"""Órdenes, detalles, idempotencia y recuperación."""
from alembic import op

revision = "001_orders"
down_revision = None


def upgrade():
    op.execute("CREATE TYPE order_state AS ENUM ('PENDIENTE', 'CONFIRMADA', 'FALLIDA')")
    op.execute("""
        CREATE TABLE orders (
            id uuid PRIMARY KEY, user_id uuid NOT NULL, estado order_state NOT NULL,
            total numeric(18,2) NOT NULL, idempotency_key varchar(128) NOT NULL,
            requested_items jsonb NOT NULL, request_id varchar(64) NOT NULL,
            prepared boolean NOT NULL, abort_requested boolean NOT NULL, failure varchar(30),
            attempts integer NOT NULL, next_attempt_at timestamptz NOT NULL DEFAULT now(),
            fecha_creacion timestamptz NOT NULL DEFAULT now(),
            fecha_actualizacion timestamptz NOT NULL DEFAULT now(),
            CONSTRAINT uq_orders_user_key UNIQUE (user_id, idempotency_key),
            CONSTRAINT ck_orders_amount_attempts CHECK (total >= 0 AND attempts >= 0),
            CONSTRAINT ck_orders_confirmed_prepared CHECK (estado <> 'CONFIRMADA' OR prepared)
        )
    """)
    op.execute("CREATE INDEX ix_orders_owner_date ON orders (user_id, fecha_creacion, id)")
    op.execute("CREATE INDEX ix_orders_date ON orders (fecha_creacion, id)")
    op.execute("CREATE INDEX ix_orders_state_date ON orders (estado, fecha_creacion, id)")
    op.execute("CREATE INDEX ix_orders_pending ON orders (next_attempt_at, id) WHERE estado = 'PENDIENTE'")
    op.execute("""
        CREATE TABLE order_items (
            id uuid PRIMARY KEY, order_id uuid NOT NULL REFERENCES orders(id) ON DELETE CASCADE,
            product_id uuid NOT NULL, product_name varchar(150) NOT NULL, cantidad integer NOT NULL,
            precio_unitario numeric(10,2) NOT NULL, subtotal numeric(18,2) NOT NULL,
            CONSTRAINT uq_order_items_product UNIQUE (order_id, product_id),
            CONSTRAINT ck_order_items_quantity CHECK (cantidad BETWEEN 1 AND 1000),
            CONSTRAINT ck_order_items_amounts CHECK (precio_unitario >= 0 AND subtotal = precio_unitario * cantidad)
        )
    """)
    op.execute("""
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'orders_app') THEN
                GRANT SELECT, INSERT ON orders TO orders_app;
                GRANT UPDATE (estado, total, prepared, abort_requested, failure, attempts,
                              next_attempt_at, fecha_actualizacion) ON orders TO orders_app;
                GRANT SELECT, INSERT ON order_items TO orders_app;
            END IF;
        END
        $$
    """)


def downgrade():
    raise RuntimeError("La reversión requiere preservar órdenes y restaurar una copia verificada")

"""Add explicit product validation and append-only catalog update auditing."""
from alembic import op

revision = "004_catalog_controls"
down_revision = "003_reservation_procedure"


def upgrade():
    op.execute("""
        CREATE TABLE public.product_audit (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            product_id uuid NOT NULL,
            actor_id uuid NOT NULL,
            request_id varchar(64) NOT NULL,
            occurred_at timestamptz NOT NULL DEFAULT clock_timestamp(),
            fields_before jsonb NOT NULL,
            fields_after jsonb NOT NULL
        )
    """)
    op.execute("CREATE INDEX ix_product_audit_request ON public.product_audit (request_id)")
    op.execute("REVOKE ALL ON public.product_audit FROM PUBLIC")
    op.execute("""
        CREATE PROCEDURE public.sp_validar_producto(IN p_id uuid, OUT product jsonb)
        LANGUAGE plpgsql SECURITY INVOKER SET search_path = pg_catalog
        AS $procedure$
        BEGIN
            SELECT jsonb_build_object(
                'id', p.id, 'nombre', p.nombre, 'estado', p.estado,
                'precio_venta', p.precio_venta::text, 'stock_disponible', p.stock - p.stock_reserved
            ) INTO product
            FROM public.products p
            WHERE p.id = p_id AND p.estado AND p.fecha_eliminacion IS NULL;
        END;
        $procedure$
    """)
    op.execute("REVOKE ALL ON PROCEDURE public.sp_validar_producto(uuid) FROM PUBLIC")
    op.execute("""
        DO $$
        BEGIN
            IF EXISTS (SELECT FROM pg_catalog.pg_roles WHERE rolname = 'products_app') THEN
                GRANT EXECUTE ON PROCEDURE public.sp_validar_producto(uuid) TO products_app;
                REVOKE ALL ON public.product_audit FROM products_app;
                GRANT SELECT, INSERT ON public.product_audit TO products_app;
            END IF;
        END
        $$
    """)


def downgrade():
    raise RuntimeError("Conserva la evidencia de auditoría al recuperar una revisión anterior")

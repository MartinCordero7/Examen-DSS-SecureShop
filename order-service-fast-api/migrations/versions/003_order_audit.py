"""Audit order creation and state changes in the same local transaction."""
from alembic import op

revision = "003_order_audit"
down_revision = "002_order_procedure"


def upgrade():
    op.execute("""
        CREATE TABLE public.order_audit (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            order_id uuid NOT NULL,
            actor_id uuid NOT NULL,
            request_id varchar(64) NOT NULL,
            outcome public.order_state NOT NULL,
            occurred_at timestamptz NOT NULL DEFAULT clock_timestamp()
        )
    """)
    op.execute("CREATE INDEX ix_order_audit_request ON public.order_audit (request_id)")
    op.execute("REVOKE ALL ON public.order_audit FROM PUBLIC")
    op.execute("""
        CREATE FUNCTION public.record_order_state() RETURNS trigger
        LANGUAGE plpgsql SECURITY INVOKER SET search_path = pg_catalog
        AS $audit$
        BEGIN
            IF TG_OP = 'INSERT' OR NEW.estado IS DISTINCT FROM OLD.estado THEN
                INSERT INTO public.order_audit (order_id, actor_id, request_id, outcome)
                VALUES (NEW.id, NEW.user_id, NEW.request_id, NEW.estado);
            END IF;
            RETURN NEW;
        END;
        $audit$
    """)
    op.execute("REVOKE ALL ON FUNCTION public.record_order_state() FROM PUBLIC")
    op.execute("""
        CREATE TRIGGER record_order_state
        AFTER INSERT OR UPDATE OF estado ON public.orders
        FOR EACH ROW EXECUTE FUNCTION public.record_order_state()
    """)
    op.execute("""
        DO $$
        BEGIN
            IF EXISTS (SELECT FROM pg_catalog.pg_roles WHERE rolname = 'orders_app') THEN
                REVOKE ALL ON public.order_audit FROM orders_app;
                GRANT SELECT, INSERT ON public.order_audit TO orders_app;
            END IF;
        END
        $$
    """)


def downgrade():
    raise RuntimeError("Conserva la evidencia de auditoría al recuperar una revisión anterior")

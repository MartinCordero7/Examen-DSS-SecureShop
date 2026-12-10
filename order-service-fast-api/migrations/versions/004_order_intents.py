"""Store retryable requests separately from orders that have a complete snapshot."""
from alembic import op

revision = "004_order_intents"
down_revision = "003_order_audit"


def upgrade():
    op.execute("""
        CREATE TABLE public.order_intents (
            id uuid PRIMARY KEY, user_id uuid NOT NULL, idempotency_key varchar(128) NOT NULL,
            requested_items jsonb NOT NULL, request_id varchar(64) NOT NULL,
            estado public.order_state NOT NULL CHECK (estado IN ('PENDIENTE', 'FALLIDA')),
            materialized boolean NOT NULL,
            abort_requested boolean NOT NULL, failure varchar(30), attempts integer NOT NULL CHECK (attempts >= 0),
            next_attempt_at timestamptz NOT NULL, fecha_creacion timestamptz NOT NULL DEFAULT now(),
            fecha_actualizacion timestamptz NOT NULL DEFAULT now(), UNIQUE (user_id, idempotency_key)
        );
        INSERT INTO public.order_intents (
            id, user_id, idempotency_key, requested_items, request_id, estado, materialized, abort_requested,
            failure, attempts, next_attempt_at, fecha_creacion, fecha_actualizacion
        )
        SELECT id, user_id, idempotency_key, requested_items, request_id,
               CASE WHEN prepared THEN 'PENDIENTE'::public.order_state ELSE estado END,
               prepared, abort_requested, failure, attempts, next_attempt_at, fecha_creacion, fecha_actualizacion
        FROM public.orders;
        DO $$
        BEGIN
            IF EXISTS (SELECT FROM public.orders o JOIN public.order_items i ON i.order_id = o.id
                       WHERE NOT o.prepared) THEN
                RAISE EXCEPTION 'Existen cabeceras sin preparar con detalles asociados';
            END IF;
        END
        $$;
        DELETE FROM public.orders WHERE NOT prepared;
        CREATE INDEX ix_order_intents_pending ON public.order_intents (next_attempt_at, id)
            WHERE estado = 'PENDIENTE' AND materialized IS FALSE;
        CREATE INDEX ix_order_intents_owner_date ON public.order_intents (user_id, fecha_creacion, id);

        CREATE TRIGGER record_order_intent_failure
        AFTER UPDATE OF estado ON public.order_intents
        FOR EACH ROW EXECUTE FUNCTION public.record_order_state();

        CREATE FUNCTION public.require_order_items() RETURNS trigger
        LANGUAGE plpgsql SECURITY INVOKER SET search_path = pg_catalog AS $$
        BEGIN
            IF NOT EXISTS (SELECT FROM public.order_items WHERE order_id = NEW.id) THEN
                RAISE check_violation USING MESSAGE = 'La orden debe tener ítems',
                    CONSTRAINT = 'orders_require_items';
            END IF;
            RETURN NULL;
        END;
        $$;
        CREATE CONSTRAINT TRIGGER orders_require_items
        AFTER INSERT ON public.orders DEFERRABLE INITIALLY DEFERRED
        FOR EACH ROW EXECUTE FUNCTION public.require_order_items();
    """)
    op.execute("""
        DO $$
        BEGIN
            IF EXISTS (SELECT FROM pg_catalog.pg_roles WHERE rolname = 'orders_app') THEN
                GRANT SELECT, INSERT ON public.order_intents TO orders_app;
                GRANT UPDATE (estado, materialized, abort_requested, failure, attempts, next_attempt_at, fecha_actualizacion)
                    ON public.order_intents TO orders_app;
            END IF;
        END
        $$
    """)


def downgrade():
    raise RuntimeError("Recupera una copia verificada antes de volver a una revisión anterior")

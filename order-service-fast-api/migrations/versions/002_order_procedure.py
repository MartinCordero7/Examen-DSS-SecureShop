"""Persist order intents and inventory snapshots using a typed PostgreSQL procedure."""
from alembic import op

revision = "002_order_procedure"
down_revision = "001_orders"


def upgrade():
    op.execute("""
        CREATE PROCEDURE public.sp_crear_orden(
            IN p_id uuid, IN p_user uuid, IN p_key text, IN p_request_id text,
            IN p_items jsonb, IN p_snapshot jsonb, OUT result_id uuid, OUT created boolean
        )
        LANGUAGE plpgsql SECURITY INVOKER SET search_path = pg_catalog
        AS $procedure$
        DECLARE
            requested jsonb;
            snapshot_items jsonb;
            stored_snapshot jsonb;
            supplied_snapshot jsonb;
            item_count integer;
            distinct_count integer;
            existing public.orders%ROWTYPE;
        BEGIN
            created := false;
            IF p_id IS NULL OR p_user IS NULL
               OR p_key IS NULL OR p_key !~ '^[A-Za-z0-9._:-]{1,128}$'
               OR p_request_id IS NULL OR p_request_id !~ '^[A-Za-z0-9._-]{1,64}$'
               OR jsonb_typeof(p_items) IS DISTINCT FROM 'array' THEN
                RAISE SQLSTATE 'SS422' USING MESSAGE = 'Orden inválida';
            END IF;
            item_count := jsonb_array_length(p_items);
            IF item_count NOT BETWEEN 1 AND 50 OR EXISTS (
                SELECT FROM jsonb_array_elements(p_items) item
                WHERE jsonb_typeof(item) IS DISTINCT FROM 'object'
                   OR jsonb_typeof(item->'cantidad') IS DISTINCT FROM 'number'
                   OR jsonb_typeof(item->'product_id') IS DISTINCT FROM 'string'
            ) THEN
                RAISE SQLSTATE 'SS422' USING MESSAGE = 'Artículos de orden inválidos';
            END IF;

            SELECT jsonb_agg(jsonb_build_object('product_id', product_id, 'cantidad', cantidad) ORDER BY product_id),
                   count(DISTINCT product_id)
              INTO requested, distinct_count
            FROM jsonb_to_recordset(p_items) item(product_id uuid, cantidad integer)
            WHERE cantidad BETWEEN 1 AND 1000;
            IF distinct_count <> item_count THEN
                RAISE SQLSTATE 'SS422' USING MESSAGE = 'Artículos de orden inválidos';
            END IF;

            IF p_snapshot IS NULL THEN
                INSERT INTO public.orders(
                    id, user_id, estado, total, idempotency_key, requested_items, request_id,
                    prepared, abort_requested, attempts, next_attempt_at
                ) VALUES (
                    p_id, p_user, 'PENDIENTE', 0, p_key, requested, p_request_id,
                    false, false, 0, clock_timestamp() + interval '5 seconds'
                )
                ON CONFLICT ON CONSTRAINT uq_orders_user_key DO NOTHING
                RETURNING id INTO result_id;
                IF FOUND THEN
                    created := true;
                    RETURN;
                END IF;
            END IF;

            IF p_snapshot IS NULL THEN
                SELECT * INTO existing FROM public.orders WHERE user_id = p_user AND idempotency_key = p_key;
            ELSE
                SELECT * INTO existing FROM public.orders WHERE user_id = p_user AND idempotency_key = p_key FOR UPDATE;
            END IF;
            IF NOT FOUND OR existing.requested_items <> requested THEN
                RAISE SQLSTATE 'SS409' USING MESSAGE = 'La clave pertenece a otra solicitud';
            END IF;
            result_id := existing.id;
            IF p_snapshot IS NULL THEN
                RETURN;
            END IF;

            IF existing.id <> p_id OR jsonb_typeof(p_snapshot) IS DISTINCT FROM 'array' THEN
                RAISE SQLSTATE 'SS409' USING MESSAGE = 'La reserva no corresponde a la orden';
            END IF;

            SELECT jsonb_agg(jsonb_build_object(
                       'product_id', product_id, 'cantidad', cantidad
                   ) ORDER BY product_id),
                   jsonb_agg(jsonb_build_array(product_id, product_name, cantidad, precio_unitario) ORDER BY product_id)
              INTO snapshot_items, supplied_snapshot
            FROM jsonb_to_recordset(p_snapshot) item(product_id uuid, cantidad integer, product_name text, precio_unitario numeric)
            WHERE char_length(product_name) BETWEEN 1 AND 150
              AND precio_unitario BETWEEN 0 AND 99999999.99
              AND precio_unitario = trunc(precio_unitario, 2);
            IF jsonb_array_length(p_snapshot) <> item_count OR snapshot_items IS DISTINCT FROM requested THEN
                RAISE SQLSTATE 'SS409' USING MESSAGE = 'La reserva no corresponde a la orden';
            END IF;

            IF existing.prepared THEN
                SELECT jsonb_agg(jsonb_build_array(product_id, product_name, cantidad, precio_unitario) ORDER BY product_id)
                  INTO stored_snapshot
                FROM public.order_items WHERE order_id = existing.id;
                IF stored_snapshot IS DISTINCT FROM supplied_snapshot THEN
                    RAISE SQLSTATE 'SS409' USING MESSAGE = 'Los precios históricos son inmutables';
                END IF;
                RETURN;
            END IF;
            IF existing.abort_requested OR existing.estado <> 'PENDIENTE' THEN
                RAISE SQLSTATE 'SS409' USING MESSAGE = 'La orden está cerrada';
            END IF;

            INSERT INTO public.order_items(id, order_id, product_id, product_name, cantidad, precio_unitario, subtotal)
            SELECT gen_random_uuid(), existing.id, product_id, product_name, cantidad,
                   precio_unitario, precio_unitario * cantidad
            FROM jsonb_to_recordset(p_snapshot) item(product_id uuid, cantidad integer, product_name text, precio_unitario numeric);

            UPDATE public.orders
            SET total = (SELECT sum(subtotal) FROM public.order_items WHERE order_id = existing.id),
                prepared = true, attempts = 0, fecha_actualizacion = now()
            WHERE id = existing.id;
        END;
        $procedure$
    """)
    op.execute("REVOKE ALL ON PROCEDURE public.sp_crear_orden(uuid, uuid, text, text, jsonb, jsonb) FROM PUBLIC")
    op.execute("""
        DO $$
        BEGIN
            IF EXISTS (SELECT FROM pg_catalog.pg_roles WHERE rolname = 'orders_app') THEN
                GRANT EXECUTE ON PROCEDURE public.sp_crear_orden(uuid, uuid, text, text, jsonb, jsonb) TO orders_app;
            END IF;
        END
        $$
    """)


def downgrade():
    op.execute("DROP PROCEDURE public.sp_crear_orden(uuid, uuid, text, text, jsonb, jsonb)")

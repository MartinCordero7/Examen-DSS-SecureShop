"""Transfer atomic reservation creation to the PostgreSQL procedure."""
from alembic import op

revision = "003_reservation_procedure"
down_revision = "002_reservations"


def upgrade():
    op.execute("""
        CREATE PROCEDURE public.sp_reservar_stock(IN p_reservation_id uuid, IN p_items jsonb)
        LANGUAGE plpgsql SECURITY INVOKER SET search_path = pg_catalog
        AS $procedure$
        DECLARE
            item_count integer;
            matched integer;
            inserted uuid;
            previous jsonb;
            requested jsonb;
        BEGIN
            IF p_reservation_id IS NULL OR jsonb_typeof(p_items) IS DISTINCT FROM 'array' THEN
                RAISE SQLSTATE 'SS409' USING MESSAGE = 'Reserva inválida';
            END IF;
            item_count := jsonb_array_length(p_items);
            IF item_count NOT BETWEEN 1 AND 50 OR EXISTS (
                SELECT FROM jsonb_array_elements(p_items) item
                WHERE jsonb_typeof(item) IS DISTINCT FROM 'object'
                   OR jsonb_typeof(item->'cantidad') IS DISTINCT FROM 'number'
                   OR jsonb_typeof(item->'product_id') IS DISTINCT FROM 'string'
            ) THEN
                RAISE SQLSTATE 'SS409' USING MESSAGE = 'Artículos de reserva inválidos';
            END IF;

            SELECT jsonb_object_agg(product_id, cantidad), count(DISTINCT product_id)
              INTO requested, matched
            FROM jsonb_to_recordset(p_items) AS item(product_id uuid, cantidad integer)
            WHERE cantidad BETWEEN 1 AND 1000;
            IF matched <> item_count THEN
                RAISE SQLSTATE 'SS409' USING MESSAGE = 'Artículos de reserva inválidos';
            END IF;

            INSERT INTO public.stock_reservations(id, estado, expires_at)
            VALUES (p_reservation_id, 'RESERVADA', clock_timestamp())
            ON CONFLICT (id) DO NOTHING
            RETURNING id INTO inserted;

            IF inserted IS NULL THEN
                PERFORM FROM public.stock_reservations WHERE id = p_reservation_id FOR UPDATE;
                SELECT jsonb_object_agg(product_id, cantidad) INTO previous
                FROM public.stock_reservation_items WHERE reservation_id = p_reservation_id;
                IF previous IS NOT NULL AND previous <> requested THEN
                    RAISE SQLSTATE 'SS409' USING MESSAGE = 'La reserva pertenece a otros artículos';
                END IF;
                RETURN;
            END IF;

            PERFORM p.id
            FROM public.products p
            JOIN jsonb_to_recordset(p_items) AS item(product_id uuid, cantidad integer) ON item.product_id = p.id
            WHERE p.estado AND p.fecha_eliminacion IS NULL
              AND p.precio_venta BETWEEN 0 AND 99999999.99
              AND p.stock - p.stock_reserved >= item.cantidad
            ORDER BY p.id
            FOR UPDATE OF p;
            GET DIAGNOSTICS matched = ROW_COUNT;
            IF matched <> item_count THEN
                RAISE SQLSTATE 'SS409' USING MESSAGE = 'Inventario no disponible';
            END IF;

            INSERT INTO public.stock_reservation_items(reservation_id, product_id, product_name, cantidad, precio_unitario)
            SELECT p_reservation_id, p.id, p.nombre, item.cantidad, p.precio_venta
            FROM public.products p
            JOIN jsonb_to_recordset(p_items) AS item(product_id uuid, cantidad integer) ON item.product_id = p.id;

            UPDATE public.products p
            SET stock_reserved = p.stock_reserved + item.cantidad, fecha_actualizacion = now()
            FROM public.stock_reservation_items item
            WHERE item.reservation_id = p_reservation_id AND item.product_id = p.id;

            UPDATE public.stock_reservations SET expires_at = clock_timestamp() + interval '5 minutes'
            WHERE id = p_reservation_id;
        END;
        $procedure$
    """)
    op.execute("REVOKE ALL ON PROCEDURE public.sp_reservar_stock(uuid, jsonb) FROM PUBLIC")
    op.execute("""
        DO $$
        BEGIN
            IF EXISTS (SELECT FROM pg_catalog.pg_roles WHERE rolname = 'products_app') THEN
                GRANT EXECUTE ON PROCEDURE public.sp_reservar_stock(uuid, jsonb) TO products_app;
            END IF;
        END
        $$
    """)


def downgrade():
    op.execute("DROP PROCEDURE public.sp_reservar_stock(uuid, jsonb)")

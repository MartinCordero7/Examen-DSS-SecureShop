BEGIN;
SET LOCAL plpgsql.check_asserts = on;

DO $$
DECLARE
    owner_id uuid := gen_random_uuid();
    fixture_order_id uuid := gen_random_uuid();
    product_id uuid := gen_random_uuid();
    rollback_id uuid := gen_random_uuid();
    missing_id uuid := gen_random_uuid();
    second_product uuid := gen_random_uuid();
    item_id uuid := gen_random_uuid();
    returned_id uuid;
    created boolean;
    constraint_seen text;
    field_seen text;
    requested jsonb := jsonb_build_array(jsonb_build_object('product_id', product_id, 'cantidad', 3));
    snapshot jsonb := jsonb_build_array(jsonb_build_object('product_id', product_id, 'cantidad', 3,
                               'product_name', 'Producto de prueba', 'precio_unitario', '0.29'));
BEGIN
    INSERT INTO public.orders (id, user_id, estado, total, idempotency_key, requested_items,
                               request_id, prepared, abort_requested, attempts)
    VALUES (fixture_order_id, owner_id, 'PENDIENTE', 0.87, 'constraint-test', requested,
            'constraint-test', true, false, 0);
    INSERT INTO public.order_items VALUES (item_id, fixture_order_id, product_id, 'Producto de prueba', 3, 0.29, 0.87);
    SET CONSTRAINTS orders_require_items IMMEDIATE;

    BEGIN
        INSERT INTO public.order_items VALUES (item_id, fixture_order_id, second_product, 'PK', 1, 1.00, 1.00);
        RAISE EXCEPTION 'Faltó el rechazo de PK';
    EXCEPTION WHEN unique_violation THEN
        GET STACKED DIAGNOSTICS constraint_seen = CONSTRAINT_NAME;
        ASSERT constraint_seen = 'order_items_pkey';
    END;

    BEGIN
        INSERT INTO public.order_items VALUES (gen_random_uuid(), missing_id, second_product, 'FK', 1, 1.00, 1.00);
        RAISE EXCEPTION 'Faltó el rechazo de FK';
    EXCEPTION WHEN foreign_key_violation THEN
        GET STACKED DIAGNOSTICS constraint_seen = CONSTRAINT_NAME;
        ASSERT constraint_seen = 'order_items_order_id_fkey';
    END;

    BEGIN
        INSERT INTO public.order_items VALUES (gen_random_uuid(), fixture_order_id, second_product, NULL, 1, 1.00, 1.00);
        RAISE EXCEPTION 'Faltó el rechazo de NOT NULL';
    EXCEPTION WHEN not_null_violation THEN
        GET STACKED DIAGNOSTICS field_seen = COLUMN_NAME;
        ASSERT field_seen = 'product_name';
    END;

    BEGIN
        INSERT INTO public.order_items VALUES (gen_random_uuid(), fixture_order_id, second_product, 'CHECK', 0, 1.00, 0.00);
        RAISE EXCEPTION 'Faltó el rechazo de CHECK';
    EXCEPTION WHEN check_violation THEN
        GET STACKED DIAGNOSTICS constraint_seen = CONSTRAINT_NAME;
        ASSERT constraint_seen = 'ck_order_items_quantity';
    END;

    BEGIN
        INSERT INTO public.order_items VALUES (gen_random_uuid(), fixture_order_id, product_id, 'UNIQUE', 1, 1.00, 1.00);
        RAISE EXCEPTION 'Faltó el rechazo de UNIQUE';
    EXCEPTION WHEN unique_violation THEN
        GET STACKED DIAGNOSTICS constraint_seen = CONSTRAINT_NAME;
        ASSERT constraint_seen = 'uq_order_items_product';
    END;

    ASSERT (SELECT count(*) = 1 AND sum(subtotal) = 0.87 FROM public.order_items AS i WHERE i.order_id = fixture_order_id);
    ASSERT NOT EXISTS (SELECT FROM public.order_items AS i WHERE i.order_id = missing_id);

    SET CONSTRAINTS orders_require_items DEFERRED;
    BEGIN
        CALL public.sp_crear_orden(rollback_id, owner_id, 'rollback-test', 'rollback-test',
                                  requested, NULL, returned_id, created);
        CALL public.sp_crear_orden(rollback_id, owner_id, 'rollback-test', 'rollback-test',
                                  requested, snapshot, returned_id, created);
        ASSERT EXISTS (SELECT FROM public.orders WHERE id = rollback_id);
        ASSERT EXISTS (SELECT FROM public.order_items AS i WHERE i.order_id = rollback_id);
        INSERT INTO public.order_items VALUES (gen_random_uuid(), rollback_id, product_id, 'Duplicado', 1, 1, 1);
        RAISE EXCEPTION 'La escritura posterior debió fallar';
    EXCEPTION WHEN unique_violation THEN
        GET STACKED DIAGNOSTICS constraint_seen = CONSTRAINT_NAME;
        ASSERT constraint_seen = 'uq_order_items_product';
    END;
    ASSERT NOT EXISTS (SELECT FROM public.orders WHERE id = rollback_id);
    ASSERT NOT EXISTS (SELECT FROM public.order_items AS i WHERE i.order_id = rollback_id);
    ASSERT NOT EXISTS (SELECT FROM public.order_audit AS a WHERE a.order_id = rollback_id);

    BEGIN
        CALL public.sp_crear_orden(missing_id, owner_id, 'header-only', 'header-only',
                                  requested, NULL, returned_id, created);
        SET CONSTRAINTS orders_require_items IMMEDIATE;
        RAISE EXCEPTION 'La cabecera sola debió rechazarse';
    EXCEPTION WHEN check_violation THEN
        GET STACKED DIAGNOSTICS constraint_seen = CONSTRAINT_NAME;
        ASSERT constraint_seen = 'orders_require_items';
    END;
    ASSERT NOT EXISTS (SELECT FROM public.orders WHERE id = missing_id);
    ASSERT NOT EXISTS (SELECT FROM public.order_items AS i WHERE i.order_id = missing_id);
END
$$;
ROLLBACK;

SELECT 'PK, FK, NOT NULL, CHECK, UNIQUE y rollback verificados';

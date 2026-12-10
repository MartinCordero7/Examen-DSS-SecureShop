BEGIN;
SET LOCAL ROLE orders_app;

DO $$
DECLARE
    owner_id uuid := pg_catalog.gen_random_uuid();
    proposed_id uuid := pg_catalog.gen_random_uuid();
    another_id uuid := pg_catalog.gen_random_uuid();
    first_product uuid := pg_catalog.gen_random_uuid();
    second_product uuid := pg_catalog.gen_random_uuid();
    key_value text := 'sql-' || proposed_id;
    returned_id uuid;
    created boolean;
    requested jsonb;
    snapshot jsonb;
BEGIN
    requested := jsonb_build_array(
        jsonb_build_object('product_id', first_product, 'cantidad', 2),
        jsonb_build_object('product_id', second_product, 'cantidad', 3)
    );
    snapshot := jsonb_build_array(
        jsonb_build_object('product_id', first_product, 'cantidad', 2,
                           'product_name', 'O''Connor', 'precio_unitario', '11.25'),
        jsonb_build_object('product_id', second_product, 'cantidad', 3,
                           'product_name', 'Segundo artículo', 'precio_unitario', '0.29')
    );
    CALL public.sp_crear_orden(proposed_id, owner_id, key_value, 'procedure-test', requested, NULL, returned_id, created);
    ASSERT created AND returned_id = proposed_id;
    ASSERT (SELECT estado = 'PENDIENTE' AND NOT prepared FROM public.orders WHERE id = returned_id);
    CALL public.sp_crear_orden(another_id, owner_id, key_value, 'retry-test', requested, NULL, returned_id, created);
    ASSERT NOT created AND returned_id = proposed_id;
    BEGIN
        CALL public.sp_crear_orden(another_id, owner_id, key_value, 'retry-test', jsonb_build_array(requested->0),
                                  NULL, returned_id, created);
        RAISE EXCEPTION 'La clave con contenido distinto debió rechazarse';
    EXCEPTION WHEN SQLSTATE 'SS409' THEN NULL;
    END;
    CALL public.sp_crear_orden(proposed_id, owner_id, key_value, 'procedure-test', requested, snapshot, returned_id, created);
    CALL public.sp_crear_orden(proposed_id, owner_id, key_value, 'procedure-test', requested, snapshot, returned_id, created);
    ASSERT (SELECT prepared AND estado = 'PENDIENTE' AND total = 23.37 FROM public.orders WHERE id = returned_id);
    ASSERT (SELECT count(*) = 2 FROM public.order_items WHERE order_id = proposed_id);
    ASSERT (SELECT subtotal = 22.50 AND product_name = 'O''Connor'
            FROM public.order_items WHERE order_id = proposed_id AND product_id = first_product);
    ASSERT EXISTS (SELECT FROM public.order_audit WHERE order_id = proposed_id
                   AND actor_id = owner_id AND request_id = 'procedure-test' AND outcome = 'PENDIENTE');
    ASSERT NOT has_table_privilege(current_user, 'public.order_audit', 'UPDATE');
    BEGIN
        DELETE FROM public.order_audit WHERE order_id = proposed_id;
        RAISE EXCEPTION 'El rol de ejecución no debe poder eliminar auditoría';
    EXCEPTION WHEN insufficient_privilege THEN NULL;
    END;
    ASSERT NOT EXISTS (
        SELECT FROM pg_catalog.pg_proc p
        CROSS JOIN LATERAL pg_catalog.aclexplode(p.proacl) a
        WHERE p.oid = 'public.sp_crear_orden(uuid,uuid,text,text,jsonb,jsonb)'::regprocedure AND a.grantee = 0
    );
END
$$;
ROLLBACK;

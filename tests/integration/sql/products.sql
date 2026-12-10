BEGIN;
SET LOCAL ROLE products_app;

DO $$
DECLARE
    first_product uuid := pg_catalog.gen_random_uuid();
    second_product uuid := pg_catalog.gen_random_uuid();
    operation uuid := pg_catalog.gen_random_uuid();
    mixed_operation uuid := pg_catalog.gen_random_uuid();
    valid_items jsonb;
    mixed_items jsonb;
    verified_product jsonb;
BEGIN
    INSERT INTO public.products(id, sku, nombre, precio_venta, stock, stock_minimo, estado)
    VALUES (first_product, first_product::text, 'O''Connor', 11.25, 2, 0, true),
           (second_product, second_product::text, 'Segundo artículo', 0.29, 2, 0, true);
    valid_items := jsonb_build_array(
        jsonb_build_object('product_id', first_product, 'cantidad', 2),
        jsonb_build_object('product_id', second_product, 'cantidad', 1)
    );
    mixed_items := valid_items || jsonb_build_object('product_id', pg_catalog.gen_random_uuid(), 'cantidad', 1);
    BEGIN
        CALL public.sp_reservar_stock(mixed_operation, mixed_items);
        RAISE EXCEPTION 'El lote con producto ausente debió rechazarse';
    EXCEPTION WHEN SQLSTATE 'SS409' THEN
        ASSERT NOT EXISTS (SELECT FROM public.stock_reservations WHERE id = mixed_operation);
        ASSERT (SELECT stock_reserved = 0 FROM public.products WHERE id = first_product);
    END;
    CALL public.sp_reservar_stock(operation, valid_items);
    CALL public.sp_reservar_stock(operation, valid_items);
    ASSERT (SELECT stock_reserved = 2 AND stock = 2 FROM public.products WHERE id = first_product);
    ASSERT (SELECT count(*) = 2 FROM public.stock_reservation_items WHERE reservation_id = operation);
    ASSERT (SELECT product_name = 'O''Connor' AND precio_unitario = 11.25
            FROM public.stock_reservation_items WHERE reservation_id = operation AND product_id = first_product);
    CALL public.sp_validar_producto(first_product, verified_product);
    ASSERT verified_product->>'stock_disponible' = '0' AND verified_product->>'precio_venta' = '11.25';
    ASSERT NOT has_table_privilege(current_user, 'public.product_audit', 'DELETE');
    BEGIN
        UPDATE public.product_audit SET request_id = 'modified';
        RAISE EXCEPTION 'El rol de ejecución no debe poder modificar auditoría';
    EXCEPTION WHEN insufficient_privilege THEN NULL;
    END;
    ASSERT NOT EXISTS (
        SELECT FROM pg_catalog.pg_proc p
        CROSS JOIN LATERAL pg_catalog.aclexplode(p.proacl) a
        WHERE p.oid = 'public.sp_reservar_stock(uuid,jsonb)'::regprocedure AND a.grantee = 0
    );
END
$$;
ROLLBACK;

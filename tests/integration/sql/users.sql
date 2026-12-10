BEGIN;
SET LOCAL ROLE users_app;

DO $$
DECLARE
    person uuid := pg_catalog.gen_random_uuid();
    identity jsonb;
BEGIN
    INSERT INTO public.users(id, cedula, nombres, apellidos, fecha_nacimiento, username, email, telefono, password)
    VALUES (person, '8880000012', 'Prueba', 'O''Connor', '1990-01-01', 'procedure.user',
            'procedure.user@example.test', '8880000013', 'fixture-invalida-para-login');
    INSERT INTO public.user_roles(user_id, role_id)
    SELECT person, id FROM public.roles WHERE rol = 'CLIENTE';
    CALL public.sp_validar_usuario(person, 'CLIENTE'::text, identity);
    ASSERT identity->>'userId' = person::text AND identity->'roles' = '["CLIENTE"]'::jsonb;
    ASSERT NOT (identity ? 'password') AND NOT (identity ? 'passwordHash');
    CALL public.sp_validar_usuario(person, 'OPERADOR'::text, identity);
    ASSERT identity IS NULL;
    CALL public.sp_validar_usuario(pg_catalog.gen_random_uuid(), NULL::text, identity);
    ASSERT identity IS NULL;
    UPDATE public.users SET estado = false WHERE id = person;
    CALL public.sp_validar_usuario(person, NULL::text, identity);
    ASSERT identity IS NULL;
    UPDATE public.users SET estado = true, fecha_eliminacion = pg_catalog.now() WHERE id = person;
    CALL public.sp_validar_usuario(person, NULL::text, identity);
    ASSERT identity IS NULL;
    ASSERT NOT EXISTS (
        SELECT FROM pg_catalog.pg_proc p
        CROSS JOIN LATERAL pg_catalog.aclexplode(p.proacl) a
        WHERE p.oid = 'public.sp_validar_usuario(uuid,text)'::regprocedure AND a.grantee = 0
    );
END
$$;
ROLLBACK;

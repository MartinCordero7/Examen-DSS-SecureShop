import type { MigrationInterface, QueryRunner } from 'typeorm';

export class ValidateUserProcedure1796832000002 implements MigrationInterface {
  async up(queryRunner: QueryRunner): Promise<void> {
    await queryRunner.query(`
      CREATE PROCEDURE public.sp_validar_usuario(
        IN p_user_id uuid, IN p_required_role text, OUT identity jsonb
      )
      LANGUAGE plpgsql
      SECURITY INVOKER
      SET search_path = pg_catalog
      AS $procedure$
      BEGIN
        SELECT jsonb_build_object(
          'userId', u.id, 'username', u.username, 'email', u.email,
          'roles', current_roles.names, 'tokenVersion', u.token_version
        )
        INTO identity
        FROM public.users u
        CROSS JOIN LATERAL (
          SELECT COALESCE(array_agg(DISTINCT r.rol ORDER BY r.rol), ARRAY[]::varchar[]) AS names
          FROM public.user_roles ur
          JOIN public.roles r ON r.id = ur.role_id AND r.estado AND r.fecha_eliminacion IS NULL
          WHERE ur.user_id = u.id AND ur.estado
        ) current_roles
        WHERE u.id = p_user_id AND u.estado AND u.fecha_eliminacion IS NULL
          AND (
            p_required_role IS NULL
            OR EXISTS (
              SELECT 1 FROM unnest(current_roles.names) role_name
              WHERE upper(btrim(role_name)) = upper(btrim(p_required_role))
            )
          );
      END;
      $procedure$;

      REVOKE ALL ON PROCEDURE public.sp_validar_usuario(uuid, text) FROM PUBLIC;
      DO $$
      BEGIN
        IF EXISTS (SELECT FROM pg_catalog.pg_roles WHERE rolname = 'users_app') THEN
          GRANT EXECUTE ON PROCEDURE public.sp_validar_usuario(uuid, text) TO users_app;
        END IF;
      END
      $$;
    `);
  }

  async down(queryRunner: QueryRunner): Promise<void> {
    await queryRunner.query('DROP PROCEDURE public.sp_validar_usuario(uuid, text)');
  }
}

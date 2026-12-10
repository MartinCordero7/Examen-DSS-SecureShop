import type { MigrationInterface, QueryRunner } from 'typeorm';

export class RolesAndGrants1796832000001 implements MigrationInterface {
  async up(queryRunner: QueryRunner): Promise<void> {
    await queryRunner.query(`
      INSERT INTO roles (rol) VALUES ('ADMIN'), ('OPERADOR'), ('CLIENTE')
      ON CONFLICT (rol) DO NOTHING;
      CREATE INDEX IF NOT EXISTS "IDX_users_login_username" ON users (lower(username));
      CREATE INDEX IF NOT EXISTS "IDX_users_login_email" ON users (lower(email));
      DO $$
      BEGIN
        IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'users_app') THEN
          GRANT SELECT, INSERT, UPDATE ON users, roles, user_roles, modulos, role_modulos, menus TO users_app;
          GRANT DELETE ON user_roles, role_modulos, menus TO users_app;
        END IF;
      END
      $$;
    `);
  }

  async down(): Promise<void> {
    throw new Error('La reversión requiere restaurar una copia verificada');
  }
}

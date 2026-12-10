import type { MigrationInterface, QueryRunner } from 'typeorm';

export class InitialUsers1796832000000 implements MigrationInterface {
  async up(queryRunner: QueryRunner): Promise<void> {
    await queryRunner.query(`
      CREATE TABLE users (
        id uuid PRIMARY KEY DEFAULT gen_random_uuid(), cedula varchar(10) NOT NULL,
        nombres varchar(100) NOT NULL, apellidos varchar(100) NOT NULL, fecha_nacimiento date NOT NULL,
        username varchar(50) NOT NULL, email varchar(150) NOT NULL, telefono varchar(10) NOT NULL,
        avatar text, password varchar(255) NOT NULL, estado boolean NOT NULL DEFAULT true,
        token_version integer NOT NULL DEFAULT 0, version integer NOT NULL DEFAULT 1,
        fecha_creacion timestamp NOT NULL DEFAULT now(),
        fecha_actualizacion timestamp NOT NULL DEFAULT now(), fecha_eliminacion timestamp,
        CONSTRAINT "CHK_users_cedula" CHECK (cedula ~ '^[0-9]{10}$'),
        CONSTRAINT "CHK_users_telefono" CHECK (telefono ~ '^[0-9]{10}$')
      );
      CREATE UNIQUE INDEX "UQ_users_cedula" ON users (cedula);
      CREATE UNIQUE INDEX "UQ_users_username" ON users (username);
      CREATE UNIQUE INDEX "UQ_users_email" ON users (email);
      CREATE UNIQUE INDEX "UQ_users_telefono" ON users (telefono);
      CREATE TABLE roles (
        id uuid PRIMARY KEY DEFAULT gen_random_uuid(), rol varchar(50) NOT NULL,
        estado boolean NOT NULL DEFAULT true, version integer NOT NULL DEFAULT 1,
        fecha_creacion timestamp NOT NULL DEFAULT now(), fecha_actualizacion timestamp NOT NULL DEFAULT now(),
        fecha_eliminacion timestamp
      );
      CREATE UNIQUE INDEX "UQ_roles_rol" ON roles (rol);
      CREATE TABLE modulos (
        id uuid PRIMARY KEY DEFAULT gen_random_uuid(), codigo varchar(50) NOT NULL,
        nombre varchar(100) NOT NULL, descripcion varchar(255), imagen_url varchar(1000),
        estado boolean NOT NULL DEFAULT true, version integer NOT NULL DEFAULT 1,
        fecha_creacion timestamp NOT NULL DEFAULT now(), fecha_actualizacion timestamp NOT NULL DEFAULT now(),
        fecha_eliminacion timestamp
      );
      CREATE UNIQUE INDEX "UQ_modulos_codigo" ON modulos (codigo);
      CREATE TABLE user_roles (
        user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        role_id uuid NOT NULL REFERENCES roles(id) ON DELETE CASCADE,
        fecha_asignacion timestamp NOT NULL DEFAULT now(), estado boolean NOT NULL DEFAULT true,
        version integer NOT NULL DEFAULT 1, fecha_actualizacion timestamp NOT NULL DEFAULT now(),
        PRIMARY KEY (user_id, role_id)
      );
      CREATE INDEX "IDX_user_roles_user" ON user_roles (user_id);
      CREATE INDEX "IDX_user_roles_role" ON user_roles (role_id);
      CREATE TABLE role_modulos (
        role_id uuid NOT NULL REFERENCES roles(id) ON DELETE CASCADE,
        modulo_id uuid NOT NULL REFERENCES modulos(id) ON DELETE CASCADE,
        fecha_asignacion timestamp NOT NULL DEFAULT now(), PRIMARY KEY (role_id, modulo_id)
      );
      CREATE INDEX "IDX_role_modulos_modulo" ON role_modulos (modulo_id);
      CREATE TABLE menus (
        id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
        modulo_id uuid NOT NULL REFERENCES modulos(id) ON DELETE CASCADE,
        padre_id uuid REFERENCES menus(id) ON DELETE RESTRICT, label varchar(100) NOT NULL,
        icon varchar(100), url varchar(255), orden integer NOT NULL DEFAULT 0,
        estado boolean NOT NULL DEFAULT true
      );
      CREATE INDEX "IDX_menus_modulo_padre" ON menus (modulo_id, padre_id);
    `);
  }

  async down(): Promise<void> {
    throw new Error('La reversión requiere restaurar una copia verificada');
  }
}

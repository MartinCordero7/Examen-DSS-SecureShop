import 'dotenv/config';
import { DataSource } from 'typeorm';
import { envSchema } from '../config/env.schema.js';
import { databaseTls } from '../config/database-tls.js';
import { InitialUsers1796832000000 } from './migrations/1796832000000-InitialUsers.js';
import { RolesAndGrants1796832000001 } from './migrations/1796832000001-RolesAndGrants.js';
import { ValidateUserProcedure1796832000002 } from './migrations/1796832000002-ValidateUserProcedure.js';

const db = envSchema.pick({
  DB_HOST: true, DB_PORT: true, DB_USERNAME: true,
  DB_DATABASE: true, DB_PASSWORD: true, DB_SSL: true, DB_CA_FILE: true,
}).parse(process.env);

export const migrations = new DataSource({
  type: 'postgres',
  host: db.DB_HOST,
  port: db.DB_PORT,
  username: db.DB_USERNAME,
  password: db.DB_PASSWORD,
  database: db.DB_DATABASE,
  ssl: databaseTls(db.DB_SSL, db.DB_CA_FILE),
  synchronize: false,
  installExtensions: false,
  migrationsTableName: 'typeorm_migrations',
  migrations: [InitialUsers1796832000000, RolesAndGrants1796832000001, ValidateUserProcedure1796832000002],
});

async function migrate() {
  await migrations.initialize();
  try {
    await migrations.runMigrations({ transaction: 'all' });
  } finally {
    await migrations.destroy();
  }
}

try {
  await migrate();
} catch {
  process.stderr.write('Error al ejecutar migraciones de usuarios. Compruebe credenciales y esquema.\n');
  process.exitCode = 1;
}

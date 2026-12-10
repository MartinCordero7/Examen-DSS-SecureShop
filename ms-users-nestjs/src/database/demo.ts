import { NestFactory } from '@nestjs/core';
import * as argon2 from 'argon2';
import { DataSource, type EntityManager } from 'typeorm';
import { AppModule } from '../app.module.js';
import { Modulo } from '../modulos/entities/modulo.entity.js';
import { Role } from '../roles/entities/role.entity.js';
import { UserRole } from '../user-roles/entities/user-role.entity.js';
import { User } from '../users/entities/user.entity.js';
import { seedAdministracion } from './seed-administracion.js';

const fixtures = [
  { role: 'ADMIN', username: 'demo.admin', suffix: '1', password: process.env.DEMO_ADMIN_PASSWORD },
  { role: 'OPERADOR', username: 'demo.operador', suffix: '2', password: process.env.DEMO_OPERATOR_PASSWORD },
];

async function seedAccount(manager: EntityManager, fixture: typeof fixtures[number]) {
  if (await manager.exists(User, { where: { username: fixture.username }, withDeleted: true })) return;
  if (!fixture.password || fixture.password.length < 16) throw new Error('Credencial de demostración inválida');
  const role = await manager.findOneByOrFail(Role, { rol: fixture.role, estado: true });
  const user = await manager.save(User, {
    username: fixture.username,
    email: `${fixture.username}@example.test`,
    cedula: `880000000${fixture.suffix}`,
    telefono: `080000000${fixture.suffix}`,
    nombres: 'Usuario de prueba',
    apellidos: fixture.role,
    fechaNacimiento: '1990-01-01',
    passwordHash: await argon2.hash(fixture.password, { type: argon2.argon2id }),
  });
  await manager.insert(UserRole, { userId: user.id, roleId: role.id });
}

async function seed() {
  const app = await NestFactory.createApplicationContext(AppModule, { logger: false });
  try {
    const db = app.get(DataSource);
    await db.transaction(async manager => {
      for (const fixture of fixtures) await seedAccount(manager, fixture);
    });
    const admin = await db.getRepository(Role).findOneBy({ rol: 'ADMIN', estado: true });
    if (admin && !(await db.getRepository(Modulo).exists({ where: { codigo: 'ADMIN' }, withDeleted: true }))) {
      await seedAdministracion(db, admin.id);
    }
  } finally {
    await app.close();
  }
}

try {
  await seed();
  process.stdout.write('Semilla de identidades de demostración aplicada\n');
} catch {
  process.stderr.write('No se pudieron sembrar las identidades de demostración\n');
  process.exitCode = 1;
}

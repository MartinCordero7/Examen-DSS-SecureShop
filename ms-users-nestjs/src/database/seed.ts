import { NestFactory } from '@nestjs/core';
import * as argon2 from 'argon2';
import { DataSource } from 'typeorm';
import { z } from 'zod';
import { AppModule } from '../app.module.js';
import { Role } from '../roles/entities/role.entity.js';
import { UserRole } from '../user-roles/entities/user-role.entity.js';
import { User } from '../users/entities/user.entity.js';
import { Modulo } from '../modulos/entities/modulo.entity.js';
import { seedAdministracion } from './seed-administracion.js';

const schema = z.object({
  BOOTSTRAP_ADMIN_USERNAME: z.string().regex(/^[a-z0-9._-]{2,50}$/),
  BOOTSTRAP_ADMIN_EMAIL: z.email().max(150).transform(value => value.toLowerCase()),
  BOOTSTRAP_ADMIN_PASSWORD: z.string().min(16).max(128),
  BOOTSTRAP_ADMIN_CEDULA: z.string().regex(/^\d{10}$/),
  BOOTSTRAP_ADMIN_TELEFONO: z.string().regex(/^\d{10}$/),
  BOOTSTRAP_ADMIN_NOMBRES: z.string().trim().min(2).max(100),
  BOOTSTRAP_ADMIN_APELLIDOS: z.string().trim().min(2).max(100),
  BOOTSTRAP_ADMIN_FECHA_NACIMIENTO: z.iso.date(),
});

async function bootstrapAdmin() {
  const parsed = schema.safeParse(process.env);
  if (!parsed.success) throw new Error('Variables BOOTSTRAP_ADMIN_* inválidas');
  const data = parsed.data;
  const app = await NestFactory.createApplicationContext(AppModule, { logger: false });
  try {
    const db = app.get(DataSource);
    const adminRoleId = await db.transaction(async manager => {
      const role = await manager.findOneOrFail(Role, { where: { rol: 'ADMIN', estado: true } });
      const existing = await manager.findOne(User, {
        where: { username: data.BOOTSTRAP_ADMIN_USERNAME }, withDeleted: true,
      });
      if (existing) {
        const assignment = await manager.findOneBy(UserRole, { userId: existing.id, roleId: role.id, estado: true });
        if (!assignment || !existing.estado || existing.fechaEliminacion || existing.email !== data.BOOTSTRAP_ADMIN_EMAIL) {
          throw new Error('El usuario existente requiere revisión');
        }
        return role.id;
      }
      const user = await manager.save(User, {
        username: data.BOOTSTRAP_ADMIN_USERNAME, email: data.BOOTSTRAP_ADMIN_EMAIL,
        cedula: data.BOOTSTRAP_ADMIN_CEDULA, telefono: data.BOOTSTRAP_ADMIN_TELEFONO,
        nombres: data.BOOTSTRAP_ADMIN_NOMBRES, apellidos: data.BOOTSTRAP_ADMIN_APELLIDOS,
        fechaNacimiento: data.BOOTSTRAP_ADMIN_FECHA_NACIMIENTO,
        passwordHash: await argon2.hash(data.BOOTSTRAP_ADMIN_PASSWORD, { type: argon2.argon2id }),
      });
      await manager.insert(UserRole, { userId: user.id, roleId: role.id });
      return role.id;
    });
    if (!(await db.getRepository(Modulo).exists({ where: { codigo: 'ADMIN' }, withDeleted: true }))) {
      await seedAdministracion(db, adminRoleId);
    }
  } finally {
    await app.close();
  }
}

try {
  await bootstrapAdmin();
  process.stdout.write('Administrador de arranque verificado\n');
} catch {
  process.stderr.write('Error en la siembra. Revise las variables de arranque y los registros existentes.\n');
  process.exitCode = 1;
}

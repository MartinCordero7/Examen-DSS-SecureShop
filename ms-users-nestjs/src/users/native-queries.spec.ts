import type { Repository } from 'typeorm';
import { User } from './entities/user.entity.js';
import { UsersService } from './users.service.js';

describe('consultas parametrizadas de identidad', () => {
  it('envía UUID y rol como parámetros del driver y obtiene solo la identidad', async () => {
    const id = 'cafdf4e7-130c-4617-9d67-516800b95938';
    const role = "ROL O'CONNOR";
    const identity = { userId: id, username: 'sample', email: 'sample@example.test', roles: [role], tokenVersion: 1 };
    const query = vi.fn().mockResolvedValue([{ identity }]);
    const service = new UsersService({ query } as unknown as Repository<User>);

    await expect(service.findActiveWithRoles(id, role)).resolves.toEqual(identity);
    expect(query).toHaveBeenCalledOnce();
    const [[statement, parameters]] = query.mock.calls;
    expect(statement).toBe('CALL public.sp_validar_usuario($1::uuid, $2::text, NULL)');
    expect(parameters).toEqual([id, role]);
  });
});

import { AppController } from './app.controller.js';

describe('AppController', () => {
  it('identifica el servicio en el endpoint health', async () => {
    const controller = new AppController({
      query: async () => [{ '?column?': 1 }],
    } as never);
    await expect(controller.health()).resolves.toMatchObject({ status: 'ok', service: 'user-service' });
  });

  it('marca indisponibilidad si falla PostgreSQL', async () => {
    const controller = new AppController({
      query: async () => { throw new Error('DB unavailable'); },
    } as never);
    await expect(controller.health()).rejects.toMatchObject({ status: 503 });
  });
});

import { INestApplication, VersioningType } from '@nestjs/common';
import { Test } from '@nestjs/testing';
import request from 'supertest';
import type { App } from 'supertest/types.js';
import { DataSource } from 'typeorm';
import { AppController } from '../src/app.controller.js';

describe('Contrato HTTP público de User Service', () => {
  let app: INestApplication<App>;
  let databaseAvailable = true;

  beforeAll(async () => {
    const fixture = await Test.createTestingModule({
      controllers: [AppController],
      providers: [{
        provide: DataSource,
        useValue: { query: async () => {
          if (!databaseAvailable) throw new Error('DB unavailable');
        } },
      }],
    }).compile();
    app = fixture.createNestApplication<INestApplication<App>>();
    app.setGlobalPrefix('api');
    app.enableVersioning({ type: VersioningType.URI, defaultVersion: '1' });
    await app.init();
  });

  it('GET /api/v1/health devuelve 200 cuando PostgreSQL responde', async () => {
    await request(app.getHttpServer()).get('/api/v1/health').expect(200);
  });

  it('GET /api/v1/health devuelve 503 ante una falla de PostgreSQL', async () => {
    databaseAvailable = false;
    await request(app.getHttpServer()).get('/api/v1/health').expect(503);
  });

  afterAll(async () => { await app?.close(); });
});

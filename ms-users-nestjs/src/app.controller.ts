import { Controller, Get, ServiceUnavailableException } from '@nestjs/common';
import { DataSource } from 'typeorm';
import { Public } from './auth/decorators/public/public.decorator.js';

@Controller()
export class AppController {
  constructor(private readonly database: DataSource) {}

  @Public()
  @Get('health')
  async health() {
    try {
      await this.database.query('SELECT 1');
    } catch {
      throw new ServiceUnavailableException('Persistencia no disponible');
    }
    return {
      status: 'ok',
      service: 'user-service',
      timestamp: new Date().toISOString(),
    };
  }
}

import { MiddlewareConsumer, Module, NestModule } from '@nestjs/common';
import { ConfigModule, ConfigService } from '@nestjs/config';
import { APP_GUARD } from '@nestjs/core';
import { ThrottlerGuard, ThrottlerModule } from '@nestjs/throttler';
import { TypeOrmModule } from '@nestjs/typeorm';
import { envSchema } from './config/env.schema.js';
import { databaseTls } from './config/database-tls.js';
import { RolesModule } from './roles/roles.module.js';
import { ModulosModule } from './modulos/modulos.module.js';
import { MenusModule } from './menus/menus.module.js';
import { UserRolesModule } from './user-roles/user-roles.module.js';
import { UsersModule } from './users/users.module.js';
import { RequestIdMiddleware } from './common/middleware/request-id/request-id.middleware.js';
import { AuthModule } from './auth/auth.module.js';
import { JwtAuthGuard } from './auth/guards/jwt-auth/jwt-auth.guard.js';
import { RolesGuard } from './auth/guards/roles/roles.guard.js';
import { AppController } from './app.controller.js';
import { gatewayTracker } from './common/gateway-tracker.js';

@Module({
  imports: [
    ConfigModule.forRoot({
      isGlobal: true,
      cache: true,
      validationSchema: envSchema,
    }),

    TypeOrmModule.forRootAsync({
      inject: [ConfigService],

      useFactory: (config: ConfigService) => ({
        type: 'postgres',
        host: config.getOrThrow<string>('DB_HOST'),
        port: Number(config.getOrThrow('DB_PORT')),
        username: config.getOrThrow<string>('DB_USERNAME'),
        password: config.getOrThrow<string>('DB_PASSWORD'),
        database: config.getOrThrow<string>('DB_DATABASE'),
        autoLoadEntities: true,

        /*
         * Secure by Design:
         * nunca modificar automáticamente
         * el esquema.
         */
        synchronize: false,
        installExtensions: false,
        uuidExtension: 'pgcrypto',
        retryAttempts: 5,
        retryDelay: 2000,
        logging: false,
        ssl: databaseTls(config.get<string>('DB_SSL'), config.get<string>('DB_CA_FILE')),
        extra: {
          max: 10,
          connectionTimeoutMillis: 5000,
          idleTimeoutMillis: 30000,
          statement_timeout: 5000,
          lock_timeout: 2500,
        },
      }),
    }),

    ThrottlerModule.forRootAsync({
      inject: [ConfigService],
      useFactory: (config: ConfigService) => ({
        getTracker: gatewayTracker(config.get<string>('GATEWAY_PROXY_HOST')),
        throttlers: [
          {
            ttl: Number(config.getOrThrow('RATE_LIMIT_TTL_MS')),
            limit: Number(config.getOrThrow('RATE_LIMIT_MAX')),
            blockDuration: Number(config.getOrThrow('RATE_LIMIT_BLOCK_MS')),
          },
        ],
      }),
    }),
    UsersModule,
    RolesModule,
    ModulosModule,
    MenusModule,
    UserRolesModule,
    AuthModule,
  ],
  controllers: [AppController],
  providers: [
    /*
     * 1. Rate Limiting
     */
    {
      provide: APP_GUARD,

      useClass: ThrottlerGuard,
    },

    /*
     * 2. Autenticación JWT
     */
    {
      provide: APP_GUARD,

      useClass: JwtAuthGuard,
    },

    /*
     * 3. Autorización por roles
     */
    {
      provide: APP_GUARD,

      useClass: RolesGuard,
    },
  ],
})
export class AppModule implements NestModule {
  configure(consumer: MiddlewareConsumer) {
    consumer.apply(RequestIdMiddleware).forRoutes('{*path}');
  }
}

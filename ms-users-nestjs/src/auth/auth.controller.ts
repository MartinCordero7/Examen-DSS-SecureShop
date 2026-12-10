import {
  Body,
  Controller,
  Get,
  Headers,
  HttpCode,
  HttpStatus,
  Post,
} from '@nestjs/common';

import { Throttle } from '@nestjs/throttler';
import { ConfigService } from '@nestjs/config';
import { AuthService } from './auth.service.js';
import { Public } from './decorators/public/public.decorator.js';
import { LoginDto } from './dto/login.dto/login.dto.js';
import { CurrentUser } from './decorators/current-user/current-user.decorator.js';
import type { AuthenticatedUser } from './interfaces/authenticated-user/authenticated-user.interface.js';
import { verifyServiceCredential } from './service-identity.js';

@Controller('auth')
export class AuthController {
  constructor(private readonly authService: AuthService, private readonly config: ConfigService) {}

  /*
   * Ruta pública.
   */
  @Public()
  @Post('login')
  @HttpCode(HttpStatus.OK)
  @Throttle({
    default: {
      limit: 5,
      ttl: 60_000,
    },
  })
  login(
    @Body()
    dto: LoginDto,
  ) {
    return this.authService.login(dto);
  }

  /*
   * Requiere JWT.
   *
   * No requiere rol particular.
   */
  @Get('me')
  @Throttle({ default: { limit: 3000, ttl: 60_000 } })
  me(
    @CurrentUser()
    user: AuthenticatedUser,
  ) {
    return user;
  }

  @Get('internal/me')
  @Throttle({ default: { limit: 3000, ttl: 60_000 } })
  serviceIdentity(@CurrentUser() user: AuthenticatedUser, @Headers('x-service-credential') credential?: string) {
    verifyServiceCredential(
      credential, this.config.get<string>('IDENTITY_PRODUCT_TOKEN'), this.config.get<string>('IDENTITY_ORDER_TOKEN'),
    );
    return user;
  }

  @Post('logout')
  @HttpCode(HttpStatus.NO_CONTENT)
  async logout(
    @CurrentUser()
    user: AuthenticatedUser,
  ): Promise<void> {
    await this.authService.logout(user.userId);
  }
}

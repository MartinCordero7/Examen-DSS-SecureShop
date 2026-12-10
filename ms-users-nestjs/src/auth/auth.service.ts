import {
  Injectable,
  OnModuleInit,
  UnauthorizedException,
} from '@nestjs/common';

import { ConfigService } from '@nestjs/config';
import { JwtService } from '@nestjs/jwt';
import * as argon2 from 'argon2';
import { randomBytes } from 'node:crypto';
import { UsersService } from '../users/users.service.js';
import { LoginDto } from './dto/login.dto/login.dto.js';
import { JwtPayload } from './interfaces/jwt-payload/jwt-payload.interface.js';
import { AttemptWindow } from '../common/attempt-window.js';

@Injectable()
export class AuthService implements OnModuleInit {
  private dummyHash = '';
  private readonly accountLimits = new AttemptWindow(5);

  constructor(
    private readonly usersService: UsersService,

    private readonly jwtService: JwtService,

    private readonly configService: ConfigService,
  ) {}

  async onModuleInit(): Promise<void> {
    /*
     * Hash ficticio para reducir
     * diferencias temporales entre:
     *
     * usuario inexistente
     * contraseña incorrecta.
     */
    this.dummyHash = await argon2.hash(randomBytes(32).toString('hex'), {
      type: argon2.argon2id,
    });
  }

  async login(dto: LoginDto) {
    this.accountLimits.take(`identifier:${dto.identifier.trim().toLowerCase()}`);
    const user = await this.usersService.findForAuthentication(dto.identifier);
    if (user) this.accountLimits.take(`account:${user.id}`);

    /*
     * Aunque no exista el usuario,
     * ejecutamos argon2.verify()
     * contra un hash ficticio.
     */
    const hash = user?.passwordHash ?? this.dummyHash;

    const validPassword = await argon2.verify(hash, dto.password);

    if (!user || !validPassword) {
      throw new UnauthorizedException('Credenciales inválidas');
    }

    const currentUser = await this.usersService.findActiveWithRoles(user.id);
    if (!currentUser || currentUser.tokenVersion !== user.tokenVersion) {
      throw new UnauthorizedException('Credenciales inválidas');
    }
    const payload: JwtPayload = {
      sub: currentUser.userId,
      username: currentUser.username,
      tokenVersion: currentUser.tokenVersion,
      typ: 'access',
    };
    const accessToken = await this.jwtService.signAsync(payload);
    return {
      accessToken,

      tokenType: 'Bearer',

      expiresIn:
        this.configService.get<number>('JWT_EXPIRES_IN_SECONDS') ?? 900,

      user: {
        id: currentUser.userId,
        username: currentUser.username,
        email: currentUser.email,
        roles: currentUser.roles,
      },
    };
  }

  async logout(userId: string): Promise<void> {
    await this.usersService.incrementTokenVersion(userId);
  }
}

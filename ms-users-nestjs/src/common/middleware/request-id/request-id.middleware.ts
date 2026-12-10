import { Injectable, Logger, NestMiddleware } from '@nestjs/common';

import { NextFunction, Request, Response } from 'express';

import { randomUUID } from 'node:crypto';
import type { AuthenticatedUser } from '../../../auth/interfaces/authenticated-user/authenticated-user.interface.js';

type RequestWithId = Request & {
  requestId?: string;
  user?: AuthenticatedUser;
};

@Injectable()
export class RequestIdMiddleware implements NestMiddleware {
  private readonly logger = new Logger('Audit');

  use(req: RequestWithId, res: Response, next: NextFunction): void {
    const received = req.header('x-request-id');

    const isValid = received && /^[A-Za-z0-9._-]{1,64}$/.test(received);

    const requestId = isValid ? received : randomUUID();

    req.requestId = requestId;

    res.setHeader('X-Request-Id', requestId);

    res.once('finish', () => {
      if (!req.user) return;
      this.logger.log(JSON.stringify({
        event: 'api_request', at: new Date().toISOString(), requestId, actor: req.user.userId,
        method: req.method, operation: req.route?.path ?? 'unmatched', status: res.statusCode,
      }));
    });

    next();
  }
}

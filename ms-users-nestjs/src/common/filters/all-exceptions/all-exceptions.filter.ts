import {
  ArgumentsHost,
  Catch,
  ExceptionFilter,
  HttpException,
  HttpStatus,
  Logger,
} from '@nestjs/common';

import { Request, Response } from 'express';
import { QueryFailedError } from 'typeorm';

export function databaseUnavailable(error: unknown): boolean {
  const cause: unknown = error instanceof QueryFailedError ? error.driverError : error;
  if (!(cause instanceof Error)) return false;
  const code = (cause as Error & { code?: string }).code ?? '';
  return /^08[0-9A-Z]{3}$/.test(code)
    || ['53300', '57P01', '57P02', '57P03', 'ECONNREFUSED', 'ECONNRESET', 'ETIMEDOUT'].includes(code)
    || cause.message === 'timeout exceeded when trying to connect'
    || cause.message === 'Connection terminated due to connection timeout';
}

type RequestWithId = Request & {
  requestId?: string;
};

@Catch()
export class AllExceptionsFilter implements ExceptionFilter {
  private readonly logger = new Logger(AllExceptionsFilter.name);

  catch(exception: unknown, host: ArgumentsHost): void {
    const ctx = host.switchToHttp();

    const response = ctx.getResponse<Response>();

    const request = ctx.getRequest<RequestWithId>();

    const isHttpException = exception instanceof HttpException;

    const unavailable = databaseUnavailable(exception);
    const status = unavailable ? HttpStatus.SERVICE_UNAVAILABLE : isHttpException
      ? exception.getStatus()
      : HttpStatus.INTERNAL_SERVER_ERROR;

    let message: string | string[] = unavailable ? 'Persistencia no disponible' : 'Internal server error';

    if (isHttpException) {
      const exceptionResponse = exception.getResponse();

      if (typeof exceptionResponse === 'string') {
        message = exceptionResponse;
      } else if (
        typeof exceptionResponse === 'object' &&
        exceptionResponse !== null &&
        'message' in exceptionResponse
      ) {
        message = (
          exceptionResponse as {
            message: string | string[];
          }
        ).message;
      }
    }

    const path = request.path;
    if (status >= HttpStatus.INTERNAL_SERVER_ERROR) {
      this.logger.error(`request_failed method=${request.method} status=${status} request_id=${request.requestId ?? 'unknown'}`);
    }

    response.status(status).json({
      statusCode: status,
      message,
      timestamp: new Date().toISOString(),
      path,
      requestId: request.requestId,
    });
  }
}

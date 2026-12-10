import { timingSafeEqual } from 'node:crypto';
import { UnauthorizedException } from '@nestjs/common';

export function verifyServiceCredential(value: string | undefined, product?: string, order?: string): void {
  const expected = product && order && product !== order ? [product, order] : [];
  if (value && /^[A-Za-z0-9]{43,128}$/.test(value)) {
    const supplied = Buffer.from(value);
    const matches = expected.map(secret => {
      const candidate = Buffer.from(secret);
      return candidate.length === supplied.length && timingSafeEqual(candidate, supplied);
    });
    if (matches.includes(true)) return;
  }
  throw new UnauthorizedException('Credencial técnica inválida');
}

import { lookup } from 'node:dns/promises';
import { isIP } from 'node:net';
import type { Request } from 'express';

function normalizeAddress(value: string | undefined): string {
  return value?.replace(/^::ffff:/, '') ?? '';
}

export function gatewayTracker(hostname: string | undefined) {
  let cached: Promise<Set<string>> | undefined;
  let refreshAt = 0;

  return async (request: Record<string, unknown>): Promise<string> => {
    const req = request as unknown as Request;
    const direct = normalizeAddress(req.socket.remoteAddress);
    const forwarded = req.header('x-forwarded-for');
    if (!hostname || !forwarded || !isIP(forwarded)) return req.ip ?? direct;

    if (!cached || Date.now() >= refreshAt) {
      refreshAt = Date.now() + 10_000;
      cached = lookup(hostname, { all: true })
        .then(results => new Set(results.map(({ address }) => normalizeAddress(address))))
        .catch(() => new Set<string>());
    }
    const gatewayAddresses = await cached;
    return gatewayAddresses.has(direct) ? normalizeAddress(forwarded) : direct;
  };
}

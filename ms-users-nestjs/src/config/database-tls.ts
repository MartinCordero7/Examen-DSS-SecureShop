import { readFileSync } from 'node:fs';

export function databaseTls(enabled: string | undefined, caFile: string | undefined) {
  return enabled === 'true'
    ? { rejectUnauthorized: true, ca: caFile ? readFileSync(caFile) : undefined }
    : false;
}

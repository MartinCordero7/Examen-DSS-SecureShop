import { HttpException, HttpStatus } from '@nestjs/common';

export class AttemptWindow {
  private readonly entries = new Map<string, { count: number; until: number }>();

  constructor(private readonly limit: number, private readonly windowMs = 60_000, private readonly capacity = 4096) {}

  take(key: string, now = Date.now()): void {
    const entry = this.entries.get(key);
    if (entry && entry.until > now) {
      if (entry.count >= this.limit) this.block();
      entry.count++;
      return;
    }
    if (!entry && this.entries.size >= this.capacity) {
      for (const [stored, value] of this.entries) {
        if (value.until <= now) this.entries.delete(stored);
      }
      if (this.entries.size >= this.capacity) this.block();
    }
    this.entries.set(key, { count: 1, until: now + this.windowMs });
  }

  private block(): never {
    throw new HttpException('Demasiados intentos. Intenta nuevamente más tarde.', HttpStatus.TOO_MANY_REQUESTS);
  }
}

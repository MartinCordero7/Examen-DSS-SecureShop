import { verifyServiceCredential } from './service-identity.js';

describe('identidad técnica para introspección', () => {
  it('acepta las dos identidades independientes', () => {
    const product = 'A'.repeat(64);
    const order = 'B'.repeat(64);
    expect(() => verifyServiceCredential(product, product, order)).not.toThrow();
    expect(() => verifyServiceCredential(order, product, order)).not.toThrow();
  });

  it('deniega una identidad ausente, desconocida o una configuración con valores duplicados', () => {
    const product = 'A'.repeat(64);
    const order = 'B'.repeat(64);
    expect(() => verifyServiceCredential(undefined, product, order)).toThrow();
    expect(() => verifyServiceCredential('C'.repeat(64), product, order)).toThrow();
    expect(() => verifyServiceCredential(product, product, product)).toThrow();
  });
});

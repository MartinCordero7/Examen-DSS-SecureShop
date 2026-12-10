import { AttemptWindow } from './attempt-window.js';
import { databaseUnavailable } from './filters/all-exceptions/all-exceptions.filter.js';

describe('límites de seguridad', () => {
  it('limita una identidad sin afectar otra y recupera la ventana al vencer', () => {
    const attempts = new AttemptWindow(2, 1000, 4);
    attempts.take('account-1', 0);
    attempts.take('account-1', 100);
    expect(() => attempts.take('account-1', 200)).toThrow();
    expect(() => attempts.take('account-2', 200)).not.toThrow();
    expect(() => attempts.take('account-1', 1000)).not.toThrow();
  });

  it('mantiene capacidad acotada y recupera entradas vencidas', () => {
    const attempts = new AttemptWindow(1, 100, 2);
    attempts.take('one', 0);
    attempts.take('two', 1);
    expect(() => attempts.take('three', 2)).toThrow();
    expect(() => attempts.take('three', 101)).not.toThrow();
  });

  it('separa fallas transitorias de persistencia de errores SQL ordinarios', () => {
    expect(databaseUnavailable(Object.assign(new Error('privado'), { code: '53300' }))).toBe(true);
    expect(databaseUnavailable(new Error('timeout exceeded when trying to connect'))).toBe(true);
    expect(databaseUnavailable(Object.assign(new Error('privado'), { code: '23505' }))).toBe(false);
  });
});

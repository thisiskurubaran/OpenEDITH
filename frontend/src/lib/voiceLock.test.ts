import { afterEach, describe, expect, it, vi } from 'vitest';
import { PIN_RE, lockNow, needsSetup, setPin, unlock, unlockToken, unlockedMinutes } from './voiceLock';

const reply = (status: number, body: unknown) =>
  Promise.resolve(new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } }));

afterEach(() => {
  vi.unstubAllGlobals();
  vi.useRealTimers();
});

describe('voice lock (window side)', () => {
  it('accepts 6 to 12 digit PINs only', () => {
    for (const ok of ['123456', '123456789012']) expect(PIN_RE.test(ok)).toBe(true);
    for (const bad of ['12345', '1234567890123', '12a456', ' 123456', '']) expect(PIN_RE.test(bad)).toBe(false);
  });

  it('makes setup compulsory while the lock is on and the voice or PIN is missing', () => {
    expect(needsSetup({ on: true, enrolled: false, pin_set: true })).toBe(true);
    expect(needsSetup({ on: true, enrolled: true, pin_set: false })).toBe(true);
    expect(needsSetup({ on: true, enrolled: true, pin_set: true })).toBe(false);
    expect(needsSetup({ on: false, enrolled: false, pin_set: false })).toBe(false);
    expect(needsSetup(null)).toBe(false); // server unreachable: don't trap the window
  });

  it('keeps the unlock token in memory until it runs out', async () => {
    vi.useFakeTimers();
    vi.stubGlobal('fetch', vi.fn(() => reply(200, { token: 'tok', expires_in: 600 })));
    expect(await unlock('482916')).toBeNull();
    expect(unlockToken()).toBe('tok');
    expect(unlockedMinutes()).toBe(10);
    vi.advanceTimersByTime(601_000);
    expect(unlockToken()).toBeNull();
  });

  it('shows the server reason for a wrong PIN and stays locked', async () => {
    await lockNow().catch(() => undefined);
    vi.stubGlobal('fetch', vi.fn(() => reply(401, { detail: 'Wrong PIN.' })));
    expect(await unlock('000000')).toBe('Wrong PIN.');
    expect(unlockToken()).toBeNull();
    expect(await setPin('111111', '000000')).toBe('Wrong PIN.');
  });

  it('locking again forgets the token', async () => {
    vi.stubGlobal('fetch', vi.fn(() => reply(200, { token: 'tok2', expires_in: 600, ended: true })));
    await unlock('482916');
    await lockNow();
    expect(unlockToken()).toBeNull();
  });
});

/**
 * Owner voice lock, window side: the lock's state, the PIN and the unlock session.
 *
 * The server keeps the PIN (hashed) and the sessions; this only calls its routes
 * (/v1/ultron/lock...). The unlock token lives in this module's memory, never in
 * storage, so a reload or a new tab locks again.
 */
import { authHeaders } from './api';
import { hub } from './phone';

export type LockState = { on: boolean; pin_set: boolean; enrolled: boolean };

/** 6 to 12 digits, the same rule as the server. */
export const PIN_RE = /^\d{6,12}$/;

/** Setup is compulsory while the lock is on and the voice or the PIN is missing. */
export const needsSetup = (s: LockState | null): boolean => !!s && s.on && (!s.enrolled || !s.pin_set);

export async function lockState(): Promise<LockState | null> {
  try {
    const r = await fetch(`${hub()}/v1/ultron/lock`, { headers: authHeaders() });
    return r.ok ? await r.json() : null;
  } catch {
    return null;
  }
}

/** POST/PUT JSON; null when it worked, else the server's message. */
async function send(method: string, path: string, body: unknown): Promise<string | null> {
  try {
    const r = await fetch(`${hub()}${path}`, {
      method,
      headers: authHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify(body),
    });
    if (r.ok) return null;
    const d = await r.json().catch(() => ({}));
    return typeof d.detail === 'string' ? d.detail : `Error ${r.status}`;
  } catch (e) {
    return `Can't reach the server: ${(e as Error).message}`;
  }
}

/** Set the PIN, or change it (needs the current one). */
export const setPin = (pin: string, oldPin?: string) =>
  send('POST', '/v1/ultron/lock/pin', oldPin ? { pin, old_pin: oldPin } : { pin });

/** Turn the lock on (no PIN needed) or off (PIN). */
export const setLockOn = (on: boolean, pin = '') => send('PUT', '/v1/ultron/lock', { on, pin });

let session: { token: string; until: number } | null = null;

/** The PIN fallback: open an unlock session. Null when it worked, else why not. */
export async function unlock(pin: string): Promise<string | null> {
  try {
    const r = await fetch(`${hub()}/v1/ultron/lock/unlock`, {
      method: 'POST',
      headers: authHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify({ pin }),
    });
    const d = await r.json().catch(() => ({}));
    if (!r.ok) return typeof d.detail === 'string' ? d.detail : `Error ${r.status}`;
    session = { token: d.token, until: Date.now() + d.expires_in * 1000 };
    return null;
  } catch (e) {
    return `Can't reach the server: ${(e as Error).message}`;
  }
}

/** The current unlock token, or null when locked (or it ran out). */
export const unlockToken = (): string | null =>
  session && Date.now() < session.until ? session.token : null;

/** Minutes left in the unlock session (0 when locked). */
export const unlockedMinutes = (): number =>
  session && Date.now() < session.until ? Math.ceil((session.until - Date.now()) / 60000) : 0;

/** Lock again now, here and on the server. */
export async function lockNow(): Promise<void> {
  session = null;
  await send('POST', '/v1/ultron/lock/end', {});
}

// A voice pass from the last accepted voice check (lib/voiceCheck): single use,
// for the request that utterance makes. Never sent for typed commands.
let voicePass: string | undefined;

export const rememberPass = (pass: string | undefined): void => {
  voicePass = pass;
};

/** Forget the voice pass (typed commands must not ride on a spoken one). */
export const dropPass = (): void => {
  voicePass = undefined;
};

/** Headers proving this request is the owner's: the unlock session if open,
 * otherwise the voice pass (spent here, so it is sent once). */
export function lockHeaders(): Record<string, string> {
  const token = unlockToken();
  if (token) return { 'X-Ultron-Unlock': token };
  const pass = voicePass;
  voicePass = undefined;
  return pass ? { 'X-Ultron-Pass': pass } : {};
}

/** A risky action (email, power, files, clicks) held for the owner's Approve click. */
export type Approval = { conversation_id: string; say: string; expires_in: number };

export async function pendingApprovals(): Promise<Approval[]> {
  try {
    const r = await fetch(`${hub()}/v1/ultron/approvals`, { headers: authHeaders() });
    return r.ok ? ((await r.json()).pending ?? []) : [];
  } catch {
    return [];
  }
}

/** The on-screen click: run the held action (approve) or drop it. Returns what to say. */
export async function decide(conversationId: string, approve: boolean): Promise<string> {
  try {
    const r = await fetch(`${hub()}/v1/ultron/approvals/${encodeURIComponent(conversationId)}`, {
      method: 'POST',
      headers: authHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify({ approve }),
    });
    const d = await r.json().catch(() => ({}));
    return r.ok ? d.text : typeof d.detail === 'string' ? d.detail : `Error ${r.status}`;
  } catch (e) {
    return `Can't reach the server: ${(e as Error).message}`;
  }
}

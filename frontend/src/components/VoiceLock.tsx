import { useState } from 'react';
import type React from 'react';
import { PIN_RE, lockNow, setLockOn, setPin, unlock, unlockedMinutes, type Approval, type LockState } from '../lib/voiceLock';

/** A masked, digits-only PIN box. */
export function PinField({ label, value, onChange, autoFocus }: { label: string; value: string; onChange: (v: string) => void; autoFocus?: boolean }) {
  return (
    <label className="jv-pin-label">
      {label}
      <input
        className="jv-pin"
        type="password"
        inputMode="numeric"
        autoComplete="off"
        maxLength={12}
        value={value}
        autoFocus={autoFocus}
        onChange={(e) => onChange(e.target.value.replace(/\D/g, ''))}
      />
    </label>
  );
}

/** Setup step: choose the PIN (or change it, once one is set). */
export function PinSetup({ lock, onSaved }: { lock: LockState | null; onSaved: () => void }) {
  const isSet = !!lock?.pin_set;
  const [old, setOld] = useState('');
  const [pin, setPinValue] = useState('');
  const [again, setAgain] = useState('');
  const [status, setStatus] = useState('');
  const ok = PIN_RE.test(pin) && pin === again && (!isSet || PIN_RE.test(old));
  const save = async () => {
    const err = await setPin(pin, isSet ? old : undefined);
    setStatus(err ?? (isSet ? 'PIN changed.' : 'PIN saved.'));
    if (!err) {
      setOld('');
      setPinValue('');
      setAgain('');
      onSaved();
    }
  };
  return (
    <>
      <h2>Your PIN</h2>
      <p>
        {isSet
          ? 'Your PIN is set. You can change it here.'
          : 'Choose a PIN of 6 to 12 digits. Use it when I don’t recognise your voice, for typed commands, and to change or turn off the voice lock.'}
      </p>
      <div className="jv-pin-form">
        {isSet && <PinField label="Current PIN" value={old} onChange={setOld} />}
        <PinField label={isSet ? 'New PIN' : 'PIN'} value={pin} onChange={setPinValue} autoFocus={!isSet} />
        <PinField label="Type it again" value={again} onChange={setAgain} />
        {again && pin !== again && <small className="jv-pin-bad">The two PINs don’t match.</small>}
        <button className="jv-reset jv-go" onClick={() => void save()} disabled={!ok}>
          {isSet ? 'Change PIN' : 'Save PIN'}
        </button>
      </div>
      <p className="jv-voice-status" role="status">{status}</p>
    </>
  );
}

/** Settings: unlock with the PIN, lock again, and turn the voice lock on or off. */
export function VoiceLockSettings({ lock, onChange, onSetup }: { lock: LockState | null; onChange: () => void; onSetup: () => void }) {
  const [pin, setPinValue] = useState('');
  const [status, setStatus] = useState('');
  const [mins, setMins] = useState(unlockedMinutes);
  if (!lock) return <p className="jv-hint">Can’t reach the server to read the voice lock.</p>;
  const run = async (fn: () => Promise<string | null>, done: string) => {
    const err = await fn();
    setStatus(err ?? done);
    setPinValue('');
    setMins(unlockedMinutes());
    onChange();
  };
  return (
    <>
      <p className="jv-hint">
        {lock.on
          ? `On: I only answer your voice${mins ? `. Unlocked with your PIN for ${mins} more min.` : '.'}`
          : 'Off: I answer any voice. Turn it back on any time.'}
      </p>
      {lock.pin_set ? (
        <>
          <PinField label="PIN" value={pin} onChange={setPinValue} />
          <div className="jv-voice-actions">
            {lock.on && !mins && (
              <button className="jv-reset" disabled={!PIN_RE.test(pin)} onClick={() => void run(() => unlock(pin), 'Unlocked for 10 minutes.')}>
                Unlock with PIN
              </button>
            )}
            {lock.on && mins > 0 && (
              <button className="jv-reset" onClick={() => void run(async () => (await lockNow(), null), 'Locked.')}>
                Lock now
              </button>
            )}
            {lock.on ? (
              <button className="jv-reset" disabled={!PIN_RE.test(pin)} onClick={() => void run(() => setLockOn(false, pin), 'Voice lock is off.')}>
                Turn voice lock off
              </button>
            ) : (
              <button className="jv-reset jv-go" onClick={() => void run(() => setLockOn(true), 'Voice lock is on.')}>
                Turn voice lock on
              </button>
            )}
          </div>
        </>
      ) : (
        <button className="jv-reset jv-go" onClick={onSetup}>Set up the voice lock</button>
      )}
      <p className="jv-voice-status" role="status">{status}</p>
    </>
  );
}

/** The PIN fallback, asked when a request was refused (423 Locked): unlock, then
 * the page sends the same request again. */
export function UnlockPrompt({ text, onUnlocked, onCancel }: { text: string; onUnlocked: () => void; onCancel: () => void }) {
  const [pin, setPinValue] = useState('');
  const [status, setStatus] = useState('');
  const go = async (e: React.FormEvent) => {
    e.preventDefault();
    const err = await unlock(pin);
    setPinValue('');
    if (err) return setStatus(err);
    onUnlocked();
  };
  return (
    <div className="jv-scrim jv-tour-scrim">
      <form className="jv-panel jv-unlock" role="dialog" aria-modal="true" aria-label="Unlock with your PIN" onSubmit={(e) => void go(e)}>
        <h2>Unlock with your PIN</h2>
        <p className="jv-hint">I only take requests from my owner. Enter your PIN and I’ll do “{text}”, and stay unlocked for 10 minutes.</p>
        <PinField label="PIN" value={pin} onChange={setPinValue} autoFocus />
        <p className="jv-voice-status" role="status">{status}</p>
        <div className="jv-voice-actions">
          <button type="button" className="jv-reset" onClick={onCancel}>Cancel</button>
          <button type="submit" className="jv-reset jv-go" disabled={!PIN_RE.test(pin)}>Unlock</button>
        </div>
      </form>
    </div>
  );
}

/** Risky actions waiting for the owner: a spoken yes isn't enough (a voice can be
 * recorded or cloned), so each needs a click here or the PIN. */
export function ApprovalCard({ items, onDecide }: { items: Approval[]; onDecide: (a: Approval, approve: boolean) => void }) {
  const [busy, setBusy] = useState('');
  if (!items.length) return null;
  return (
    <section className="jv-panel jv-approve" role="alertdialog" aria-label="Waiting for your approval">
      <h2>Waiting for your approval</h2>
      {items.map((a) => (
        <div key={a.conversation_id} className="jv-approve-item">
          <p>{a.say}</p>
          <div className="jv-voice-actions">
            <button
              className="jv-reset"
              disabled={busy === a.conversation_id}
              onClick={() => (setBusy(a.conversation_id), onDecide(a, false))}
            >
              Cancel
            </button>
            <button
              className="jv-reset jv-go"
              disabled={busy === a.conversation_id}
              onClick={() => (setBusy(a.conversation_id), onDecide(a, true))}
            >
              Approve
            </button>
          </div>
        </div>
      ))}
    </section>
  );
}

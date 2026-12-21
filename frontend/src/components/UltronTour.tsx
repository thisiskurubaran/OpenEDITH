import { useEffect, useRef, useState } from 'react';
import { Check, Mic, Square } from 'lucide-react';
import { authHeaders } from '../lib/api';
import { hub } from '../lib/phone';
import { lockState, needsSetup, PIN_RE, type LockState } from '../lib/voiceLock';
import { PinField, PinSetup } from './VoiceLock';

/** First-run tour of the Ultron window; step VOICE records the owner's voiceprint
 *  and step PIN sets the owner's PIN. Both are required while the voice lock is on. */
export const VOICE = 4;
export const PIN = 5;
const MAX_MS = 10000;

type Clip = { blob: Blob; secs: number };
type Voice = { lines: string[]; verify_line?: string; enrolled: boolean } | null;

// What Ultron can do, grouped, with something to say for each (matches its tools).
const SKILLS: Array<[string, string, string]> = [
  ['Everyday', 'Weather, web search, news, reminders, your Google Calendar, a morning brief', '“Hey Edith, remind me at 6 to call mom”'],
  ['Mail', 'Reads your unread Gmail and drafts replies; nothing is sent until you say yes', '“Hey Edith, any new email?”'],
  ['Your PC', 'Opens and closes apps and sites, finds and moves files, music and volume, brightness, lock, sleep, startup apps, clean temp files', '“Hey Edith, open Spotify and turn the volume up”'],
  ['Screen and browser', 'Reads what is on your screen, drives a browser (open, click, type, read pages)', '“Hey Edith, what is on my screen?”'],
  ['System', 'Live CPU, memory, graphics and app usage; a full system check scored in percent', '“Hey Edith, system check please”'],
  ['Memory', 'Remembers facts you tell it, recalls or forgets them', '“Hey Edith, remember I live in Pune”'],
  ['Itself', 'Runs its own regression tests, checks the health of your PC, and restarts itself', '“Hey Edith, run a self test”'],
  ['Security', 'Bug-bounty recon on programs you are authorized for, with findings and a report', '“Hey Edith, start a bug bounty on example.com”'],
  ['Your voice', 'Answers only your voice. Your PIN gets you in when I don’t recognise you, and is needed to reset your voice or turn the lock off', '“Hey Edith, learn my voice”'],
];

export function UltronTour({ start, onClose }: { start: number; onClose: () => void }) {
  const [step, setStep] = useState(start);
  const [voice, setVoice] = useState<Voice>(null);
  const [lock, setLock] = useState<LockState | null>(null);
  const refresh = () => void lockState().then(setLock);
  useEffect(() => {
    fetch(hub() + '/v1/ultron/voice', { headers: authHeaders() })
      .then((r) => (r.ok ? r.json() : null))
      .then((d) => d && setVoice(d))
      .catch(() => undefined);
    refresh();
  }, []);
  const steps = ['Welcome', 'Talking', 'What I can do', 'Your screen', 'Your voice', 'Your PIN', 'Ready'];
  const last = step === steps.length - 1;
  // Owner voice lock: while it is on, setup can't be skipped or finished without
  // the voice and the PIN (it's what keeps Ultron from obeying anyone else).
  const required = needsSetup(lock);
  const missing = lock && !lock.enrolled ? VOICE : lock && !lock.pin_set ? PIN : null;
  const close = () => (required && missing !== null ? setStep(missing) : onClose());
  return (
    <div className="jv-scrim jv-tour-scrim">
      <section className="jv-panel jv-tour" role="dialog" aria-modal="true" aria-label={`Setup: ${steps[step]}`}>
        <div className="jv-tour-dots" aria-hidden>
          {steps.map((s, i) => <span key={s} className={i === step ? 'on' : i < step ? 'done' : ''} />)}
        </div>
        <small className="jv-tour-count">Step {step + 1} of {steps.length} · {steps[step]}</small>
        {step === 0 && (
          <>
            <h2>I'm Edith</h2>
            <p>Your assistant on this PC. I answer questions, run your PC, read your mail, set reminders and check on your system, all by voice.</p>
            <p>This quick setup shows you around and learns your voice, so I only take orders from you. It takes about a minute.</p>
          </>
        )}
        {step === 1 && (
          <>
            <h2>Talking to me</h2>
            <ul>
              <li>Start with <b>“Hey Edith”</b>, then ask. For a minute after I answer, just keep talking.</li>
              <li>Press <kbd>Space</kbd>, click the orb, or toggle <b>Hands-free</b> to listen without pressing a button.</li>
              <li>Talk over me, or say <b>“stop”</b>, to cut me off.</li>
              <li>Prefer typing? Use the box at the bottom.</li>
              <li>Anything that sends, deletes, pays or posts waits for your <b>“yes”</b>.</li>
            </ul>
          </>
        )}
        {step === 2 && (
          <>
            <h2>What I can do</h2>
            <dl className="jv-skills">
              {SKILLS.map(([name, what, ex]) => (
                <div key={name}>
                  <dt>{name}</dt>
                  <dd>{what}<small>{ex}</small></dd>
                </div>
              ))}
            </dl>
          </>
        )}
        {step === 3 && (
          <>
            <h2>Your screen</h2>
            <ul>
              <li><b>Left:</b> the transcript of what we said.</li>
              <li><b>Right:</b> System (CPU, memory, graphics, brain speed), Now (what I'm doing) and Self test.</li>
              <li>Click a card's title to fold it away.</li>
              <li><b>Top right:</b> everything I did, and Settings. Settings can reset your voice and replay this tour.</li>
            </ul>
          </>
        )}
        {step === VOICE && <VoiceSetup voice={voice} setVoice={setVoice} onChange={refresh} />}
        {step === PIN && <PinSetup lock={lock} onSaved={refresh} />}
        {last && required && (
          <p className="jv-pin-bad" role="alert">
            {missing === VOICE ? 'I still need to learn your voice.' : 'You still need to choose a PIN.'}
          </p>
        )}
        {last && (
          <>
            <h2>You're set</h2>
            <p>Try saying:</p>
            <ul>
              <li>“Hey Edith, what's the weather?”</li>
              <li>“Hey Edith, system check please.”</li>
              <li>“Hey Edith, remind me in ten minutes to stretch.”</li>
            </ul>
            <p>Press <kbd>Space</kbd> or turn on <b>Hands-free</b> below the orb to start listening.</p>
          </>
        )}
        <footer className="jv-tour-foot">
          {!last && !required && <button className="jv-reset" onClick={onClose}>{step >= VOICE ? 'Later' : 'Skip setup'}</button>}
          <span />
          {step > 0 && <button className="jv-reset" onClick={() => setStep(step - 1)}>Back</button>}
          <button className="jv-reset jv-go" onClick={() => (last ? close() : setStep(step + 1))} autoFocus>
            {last ? 'Finish' : 'Next'}
          </button>
        </footer>
      </section>
    </div>
  );
}

function VoiceSetup({ voice, setVoice, onChange }: { voice: Voice; setVoice: (v: Voice) => void; onChange: () => void }) {
  // The learning lines, then the check line: saved only if the check sounds the same.
  const lines = voice ? [...voice.lines, ...(voice.verify_line ? [voice.verify_line] : [])] : [];
  const enrolled = !!voice?.enrolled;
  const setEnrolled = (e: boolean) => (voice && setVoice({ ...voice, enrolled: e }), onChange());
  const [clips, setClips] = useState<(Clip | null)[]>([null, null, null, null]);
  const [pin, setPin] = useState(''); // re-learning or resetting needs the PIN
  const [rec, setRec] = useState<number | null>(null); // line being recorded
  const [secs, setSecs] = useState(0);
  const [status, setStatus] = useState('');
  const recRef = useRef<{ r: MediaRecorder; stream: MediaStream; t0: number; timer: number } | null>(null);

  useEffect(() => () => recRef.current?.stream.getTracks().forEach((t) => t.stop()), []);

  const stop = () => recRef.current?.r.state === 'recording' && recRef.current.r.stop();

  const record = async (i: number) => {
    if (rec !== null) return stop();
    setStatus('');
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true } });
      const r = new MediaRecorder(stream);
      const parts: Blob[] = [];
      r.ondataavailable = (e) => e.data.size && parts.push(e.data);
      const t0 = performance.now();
      r.onstop = () => {
        clearInterval(recRef.current?.timer);
        stream.getTracks().forEach((t) => t.stop());
        const s = (performance.now() - t0) / 1000;
        recRef.current = null;
        setRec(null);
        if (s < 1.5) return setStatus('That was too short. Press record, read the whole sentence, then stop.');
        setClips((c) => c.map((x, j) => (j === i ? { blob: new Blob(parts, { type: r.mimeType }), secs: s } : x)));
      };
      r.start();
      const timer = window.setInterval(() => {
        const ms = performance.now() - t0;
        setSecs(ms / 1000);
        if (ms > MAX_MS) r.stop();
      }, 100);
      recRef.current = { r, stream, t0, timer };
      setSecs(0);
      setRec(i);
    } catch (e) {
      setStatus(`Microphone unavailable: ${(e as Error).message}`);
    }
  };

  const save = async () => {
    const form = new FormData();
    const check = voice?.verify_line ? lines.length - 1 : -1;
    clips.forEach((c, i) => c && form.append(i === check ? 'verify' : `clip${i}`, c.blob, `clip${i}.webm`));
    setStatus('Learning your voice…');
    try {
      const headers = authHeaders(enrolled ? { 'X-Ultron-Pin': pin } : {});
      const r = await fetch(hub() + '/v1/ultron/voice', { method: 'POST', headers, body: form });
      const d = await r.json().catch(() => ({}));
      if (!r.ok) throw new Error(d.detail || `error ${r.status}`);
      setEnrolled(true);
      setPin('');
      setClips(lines.map(() => null));
      setStatus('Done. From now on I only take orders from your voice.');
    } catch (e) {
      setStatus(`Couldn't save it: ${(e as Error).message}`);
    }
  };

  const forget = async () => {
    try {
      const r = await fetch(hub() + '/v1/ultron/voice', { method: 'DELETE', headers: authHeaders({ 'X-Ultron-Pin': pin }) });
      const d = await r.json().catch(() => ({}));
      if (!r.ok) throw new Error(d.detail || `error ${r.status}`);
      setPin('');
      setEnrolled(false);
      setStatus('Forgotten. Record your voice again: until then I answer no one by voice.');
    } catch (e) {
      setStatus(`Couldn't reset it: ${(e as Error).message}`);
    }
  };

  const next = clips.slice(0, lines.length || 4).findIndex((c) => !c);
  const needPin = enrolled && !PIN_RE.test(pin);
  return (
    <>
      <h2>Your voice</h2>
      <p>
        {enrolled
          ? 'I already know your voice. To replace it, enter your PIN and record again.'
          : 'Read each sentence out loud in your normal voice. I use the first ones to learn your voice and the last one to check it, so I can tell you apart from my own voice, videos and other people.'}
      </p>
      <ol className="jv-voice">
        {(lines.length ? lines : ['…', '…', '…', '…']).map((line, i) => (
          <li key={i} className={rec === i ? 'rec' : clips[i] ? 'ok' : i === next ? 'next' : ''}>
            <span className="jv-voice-line">“{line}”</span>
            <button
              className="jv-icon"
              onClick={() => void record(i)}
              disabled={!lines.length || (rec !== null && rec !== i)}
              aria-label={rec === i ? 'Stop recording' : clips[i] ? 'Record again' : 'Record'}
            >
              {rec === i ? <Square size={16} /> : clips[i] ? <Check size={16} /> : <Mic size={16} />}
            </button>
            {rec === i && <small className="jv-voice-rec">● Recording {secs.toFixed(1)} s · click to stop</small>}
          </li>
        ))}
      </ol>
      {enrolled && <PinField label="PIN" value={pin} onChange={setPin} />}
      <div className="jv-voice-actions">
        <button className="jv-reset jv-go" onClick={() => void save()} disabled={next !== -1 || rec !== null || needPin}>
          Save as my voice
        </button>
        {enrolled && <button className="jv-reset" onClick={() => void forget()} disabled={needPin}>Reset my voice</button>}
      </div>
      <p className="jv-voice-status" role="status">{status}</p>
    </>
  );
}

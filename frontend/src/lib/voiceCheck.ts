/**
 * "Is the owner talking?" for one utterance of the Ultron window.
 *
 * Two ways in, one server call: the browser ears keep raw mic audio in a ring
 * buffer, the local Whisper ears keep the recorded clip. Both POST raw 16-bit
 * mono PCM to /v1/ultron/voice/check, which answers { owner, score, too_short? }.
 *
 * Owner voice lock: the check fails closed. A clip too short to judge, a missing
 * or broken model, or no answer at all means no. A yes carries a single-use voice
 * pass, kept here (rememberPass) for the request that follows.
 */
import { authHeaders } from './api';
import { hub } from './phone';
import { rememberPass } from './voiceLock';

/** owner: answer it. short: rejected only because it was too short to judge.
 * reason: the server's reason (owner, stranger, too_short, not_enrolled, no_model, error). */
export type Verdict = { owner: boolean; short: boolean; reason?: string };

const FAILED: Verdict = { owner: false, short: false, reason: 'error' };
// A hung server must not hang the reply: give up, and fail closed (the check takes ~0.3 s).
const CHECK_TIMEOUT_MS = 2000;

/** Server voice check of raw 16-bit mono PCM at `rate` Hz. */
export async function checkOwnerPcm(pcm: Int16Array<ArrayBuffer>, rate: number): Promise<Verdict> {
  try {
    const r = await fetch(`${hub()}/v1/ultron/voice/check?rate=${rate}`, {
      method: 'POST',
      headers: authHeaders({ 'Content-Type': 'application/octet-stream' }),
      body: pcm,
      signal: AbortSignal.timeout(CHECK_TIMEOUT_MS),
    });
    if (!r.ok) return FAILED;
    const d = await r.json();
    console.info('[ultron] voice check', d.reason, d.score);
    const owner = d.owner === true;
    rememberPass(owner ? d.pass : undefined);
    return { owner, short: d.too_short === true, reason: d.reason };
  } catch (e) {
    console.warn('[ultron] voice check failed:', e);
    rememberPass(undefined);
    return FAILED;
  }
}

/** No audio for an utterance (no mic buffer, or it couldn't be decoded): an empty
 * clip, which the server refuses (too short to judge). */
export const checkNoAudio = (): Promise<Verdict> => checkOwnerPcm(new Int16Array(0), 16000);

/** The same check for a recorded utterance (the local Whisper ears): decode the
 * clip to 16 kHz mono PCM first, since the browser recorded webm/opus. */
export async function isOwnerBlob(blob: Blob): Promise<Verdict> {
  try {
    const audio = await new OfflineAudioContext(1, 1, 16000).decodeAudioData(await blob.arrayBuffer());
    const data = audio.getChannelData(0).subarray(0, 16000 * 25); // server takes at most 30 s
    const pcm = new Int16Array(data.length);
    for (let i = 0; i < data.length; i++) pcm[i] = Math.max(-1, Math.min(1, data[i])) * 32767;
    return await checkOwnerPcm(pcm, 16000);
  } catch (e) {
    console.warn('[ultron] voice check: could not decode the recording:', e);
    return checkNoAudio();
  }
}

/** What the window shows for an utterance it didn't act on. */
export function ignoredNote(said: string, v: Verdict): string {
  if (v.short) return `Didn't act on “${said}”: too short to tell it's you. Say a bit more, or unlock with your PIN.`;
  if (v.reason === 'not_enrolled') return `Didn't act on “${said}”: set up your voice first.`;
  if (v.reason && v.reason !== 'stranger')
    return `Didn't act on “${said}”: I couldn't check your voice, so I didn't act. Unlock with your PIN.`;
  return `Ignored “${said}” (not your voice).`;
}

/** Is this system line one of ignoredNote's? The transcript hides other system lines. */
export const isIgnoredNote = (text: string): boolean =>
  text.startsWith('Didn\'t act on “') || text.endsWith('(not your voice).');

/**
 * The window answers only its owner's voice, and the check fails closed (owner
 * voice lock): a short clip, a broken or missing model, a hung or unreachable
 * server all mean no. A yes carries a single-use voice pass for the next request.
 *
 * The server side (voice_id.check, the voice pass, /reply's 423) is covered by
 * tests/test_voice_id.py and tests/test_voice_lock.py.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { checkNoAudio, checkOwnerPcm, ignoredNote, isIgnoredNote, isOwnerBlob } from './voiceCheck';
import { dropPass, lockHeaders } from './voiceLock';

type FetchArgs = [string, RequestInit];

/** fetch stub that answers `body`, remembering how it was called. */
function stubFetch(body: unknown, ok = true) {
  const mock = vi.fn(async (..._args: FetchArgs) => ({ ok, json: async () => body }));
  vi.stubGlobal('fetch', mock);
  return mock;
}

/** OfflineAudioContext stand-in: decodeAudioData hands back `samples` of audio. */
function stubDecode(samples: number) {
  vi.stubGlobal(
    'OfflineAudioContext',
    class {
      async decodeAudioData() {
        return { getChannelData: () => new Float32Array(samples).fill(0.1) };
      }
    },
  );
}

beforeEach(() => {
  vi.spyOn(console, 'info').mockImplementation(() => {});
  vi.spyOn(console, 'warn').mockImplementation(() => {});
  dropPass();
});

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe('checkOwnerPcm', () => {
  it('posts the PCM and rejects a voice that is not the owner', async () => {
    const fetchMock = stubFetch({ owner: false, score: 0.1, reason: 'stranger' });
    const pcm = new Int16Array(16000);

    expect(await checkOwnerPcm(pcm, 16000)).toEqual({ owner: false, short: false, reason: 'stranger' });
    expect(lockHeaders()).toEqual({}); // no pass for a stranger

    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toBe('/v1/ultron/voice/check?rate=16000');
    expect(init.method).toBe('POST');
    expect(init.body).toBe(pcm);
    expect((init.headers as Record<string, string>)['Content-Type']).toBe('application/octet-stream');
  });

  it('accepts the owner and keeps the pass for one request only', async () => {
    stubFetch({ owner: true, score: 0.42, reason: 'owner', pass: 'p1' });
    expect(await checkOwnerPcm(new Int16Array(16000), 16000)).toEqual({ owner: true, short: false, reason: 'owner' });
    expect(lockHeaders()).toEqual({ 'X-Ultron-Pass': 'p1' });
    expect(lockHeaders()).toEqual({}); // spent
  });

  it('a typed command never rides on a spoken pass', async () => {
    stubFetch({ owner: true, score: 0.42, reason: 'owner', pass: 'p2' });
    await checkOwnerPcm(new Int16Array(16000), 16000);
    dropPass();
    expect(lockHeaders()).toEqual({});
  });

  it('rejects a clip too short to judge', async () => {
    stubFetch({ owner: false, score: null, reason: 'too_short', too_short: true });
    expect(await checkOwnerPcm(new Int16Array(3200), 16000)).toEqual({ owner: false, short: true, reason: 'too_short' });
  });

  it('rejects when the model is missing or broke', async () => {
    stubFetch({ owner: false, score: null, reason: 'error' });
    expect((await checkOwnerPcm(new Int16Array(16000), 16000)).owner).toBe(false);
    stubFetch({ detail: 'nope' }, false); // an error status
    expect((await checkOwnerPcm(new Int16Array(16000), 16000)).owner).toBe(false);
  });

  it('gives up on a hung server and fails closed', async () => {
    // fetch only settles when the timeout aborts it.
    const fetchMock = vi.fn(
      (_url: string, init: RequestInit) =>
        new Promise((_resolve, reject) => {
          const s = init.signal!;
          if (s.aborted) reject(s.reason);
          else s.addEventListener('abort', () => reject(s.reason));
        }),
    );
    vi.stubGlobal('fetch', fetchMock);
    vi.spyOn(AbortSignal, 'timeout').mockImplementation(() => AbortSignal.abort(new DOMException('timed out', 'TimeoutError')));

    expect((await checkNoAudio()).owner).toBe(false);
    expect(AbortSignal.timeout).toHaveBeenCalledWith(2000);
  });

  it('fails closed when the server is unreachable', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async () => {
        throw new Error('server unreachable');
      }),
    );
    expect((await checkOwnerPcm(new Int16Array(16000), 16000)).owner).toBe(false);
    expect(lockHeaders()).toEqual({});
  });
});

describe('isOwnerBlob', () => {
  it('decodes a recorded utterance to 16 kHz mono and checks it', async () => {
    const fetchMock = stubFetch({ owner: false, score: 0.05, reason: 'stranger' });
    stubDecode(16000 * 2); // the recorder's clip, as the decoder sees it

    expect((await isOwnerBlob(new Blob([new Uint8Array(4000)]))).owner).toBe(false);

    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toBe('/v1/ultron/voice/check?rate=16000');
    expect((init.body as Int16Array).length).toBe(16000 * 2); // samples, not seconds
  });

  it('sends an undecodable clip as empty, which the server refuses', async () => {
    const fetchMock = stubFetch({ owner: false, score: null, reason: 'too_short', too_short: true });
    vi.stubGlobal(
      'OfflineAudioContext',
      class {
        async decodeAudioData() {
          throw new Error('not audio');
        }
      },
    );

    expect((await isOwnerBlob(new Blob([new Uint8Array(4000)]))).short).toBe(true);
    expect((fetchMock.mock.calls[0][1].body as Int16Array).length).toBe(0);
  });
});

describe('ignoredNote', () => {
  it('says why it did not act', () => {
    expect(ignoredNote('yes', { owner: false, short: false, reason: 'stranger' })).toBe('Ignored “yes” (not your voice).');
    expect(ignoredNote('yes', { owner: false, short: true, reason: 'too_short' })).toContain('unlock with your PIN');
    expect(ignoredNote('hi', { owner: false, short: false, reason: 'error' })).toContain("couldn't check your voice");
    expect(ignoredNote('hi', { owner: false, short: false, reason: 'not_enrolled' })).toContain('set up your voice');
  });

  it('every note is shown in the transcript, other system lines are not', () => {
    for (const reason of ['stranger', 'too_short', 'error', 'not_enrolled'])
      expect(isIgnoredNote(ignoredNote('yes', { owner: false, short: reason === 'too_short', reason }))).toBe(true);
    expect(isIgnoredNote('Press Space or tap the core to talk.')).toBe(false);
  });
});

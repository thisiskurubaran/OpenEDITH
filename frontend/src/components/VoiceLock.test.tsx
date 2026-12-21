import { renderToStaticMarkup } from 'react-dom/server';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { ApprovalCard } from './VoiceLock';
import { decide, pendingApprovals } from '../lib/voiceLock';

const reply = (status: number, body: unknown) =>
  Promise.resolve(new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } }));

afterEach(() => vi.unstubAllGlobals());

describe('approval card', () => {
  const item = { conversation_id: 'voice', say: 'I’m about to shut down the PC.', expires_in: 90 };

  it('shows nothing when no action is waiting', () => {
    expect(renderToStaticMarkup(<ApprovalCard items={[]} onDecide={() => undefined} />)).toBe('');
  });

  it('shows the held action with Approve and Cancel', () => {
    const html = renderToStaticMarkup(<ApprovalCard items={[item]} onDecide={() => undefined} />);
    expect(html).toContain('Waiting for your approval');
    expect(html).toContain('shut down the PC');
    expect(html).toContain('>Approve<');
    expect(html).toContain('>Cancel<');
  });

  it('lists what is waiting and posts the click', async () => {
    const fetchMock = vi.fn((url: string, init?: RequestInit) =>
      url.endsWith('/approvals') ? reply(200, { pending: [item] }) : reply(200, { text: `ok ${init?.body}` }),
    );
    vi.stubGlobal('fetch', fetchMock);
    expect(await pendingApprovals()).toEqual([item]);
    expect(await decide('voice', true)).toBe('ok {"approve":true}');
    const [url, init] = fetchMock.mock.calls[1];
    expect(url).toBe('/v1/ultron/approvals/voice');
    expect(init?.method).toBe('POST');
  });

  it('reports a click that came too late', async () => {
    vi.stubGlobal('fetch', vi.fn(() => reply(404, { detail: 'Nothing is waiting for approval.' })));
    expect(await decide('voice', true)).toBe('Nothing is waiting for approval.');
  });
});

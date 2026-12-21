import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it } from 'vitest';
import { Specs } from './Specs';

const activity = { current: { effort: 'easy' as const, tools: 0, wakeAt: -Infinity, doneAt: -Infinity, errorAt: -Infinity } };

describe('Specs (Edith glasses)', () => {
  const html = renderToStaticMarkup(<Specs phase="idle" level={{ current: 0 }} activity={activity} time="09:41" />);

  it('draws two lenses, each with a wave line', () => {
    expect(html.match(/class="lens"/g)).toHaveLength(2);
    expect(html.match(/class="wave"/g)).toHaveLength(2);
  });

  it('shows the time on the left lens only', () => {
    expect(html.match(/09:41/g)).toHaveLength(1);
  });

  it('is decorative: hidden from screen readers (the core button carries the label)', () => {
    expect(html).toMatch(/^<svg[^>]*aria-hidden="true"/);
  });
});

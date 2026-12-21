import { describe, expect, it } from 'vitest';
import { afterWake, heardWake } from './wake';

describe('Hey EDITH wake phrase', () => {
  it.each([
    "Hey EDITH, what's the weather?",
    ' hey, edith.',
    'Okay EDITH remind me at six',
    'hey edit what is on my screen',
    'so, hey EDITH, lights off',
  ])('wakes on %j', (said) => {
    expect(heardWake(said)).toBe(true);
  });

  it.each(['EDITH', 'edit this file', "Ultron, what's the weather?", 'the iron throne', 'old ron', 'hey there'])(
    'ignores %j',
    (said) => {
      expect(heardWake(said)).toBe(false);
    },
  );

  it('keeps only what was said after the wake phrase', () => {
    expect(afterWake("Hey EDITH, what's the time?")).toBe("what's the time?");
    expect(afterWake('so, hey EDITH, lights off.')).toBe('lights off.');
    expect(afterWake('Hey EDITH.')).toBe('');
  });
});

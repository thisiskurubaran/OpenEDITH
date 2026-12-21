import { describe, expect, it } from 'vitest';
import { afterWake, heardWake } from './wake';

describe('Hey Edith wake phrase', () => {
  it.each([
    "Hey Edith, what's the weather?",
    ' hey, edith.',
    'Okay Edith remind me at six',
    'hey edit what is on my screen',
    'so, hey Edith, lights off',
  ])('wakes on %j', (said) => {
    expect(heardWake(said)).toBe(true);
  });

  it.each(['Edith', 'edit this file', "Ultron, what's the weather?", 'the iron throne', 'old ron', 'hey there'])(
    'ignores %j',
    (said) => {
      expect(heardWake(said)).toBe(false);
    },
  );

  it('keeps only what was said after the wake phrase', () => {
    expect(afterWake("Hey Edith, what's the time?")).toBe("what's the time?");
    expect(afterWake('so, hey Edith, lights off.')).toBe('lights off.');
    expect(afterWake('Hey Edith.')).toBe('');
  });
});

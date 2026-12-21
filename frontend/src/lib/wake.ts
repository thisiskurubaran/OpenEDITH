/** The wake phrase, "Hey Edith", and how speech-to-text tends to spell it.
 *
 * Copy of src/ultron/wake.py: tests/test_wake.py fails if GREETING or NAME
 * differ between the two. A greeting must come first, because plain "Edith"
 * is often heard as "edit". "Ultron" no longer wakes it. */

export const WAKE_WORD = 'Hey EDITH'; // as shown on screen; matching ignores case
export const GREETING = '(hey|hi|hay|okay|ok)';
export const NAME = '(edith|edyth|edythe|eadith|eddith|edit)';
const PATTERN = `${GREETING}\\W*${NAME}`;

/** The wake phrase anywhere in what was heard. */
export const WAKE = new RegExp(`\\b${PATTERN}\\b`, 'i');

/** True when `said` contains the wake phrase. */
export function heardWake(said: string): boolean {
  return WAKE.test(said);
}

/** What was said after the wake phrase ('' if nothing came after it). */
export function afterWake(said: string): string {
  return said.replace(new RegExp(`^.*?${PATTERN}\\b[\\s,.!?]*`, 'i'), '').trim();
}

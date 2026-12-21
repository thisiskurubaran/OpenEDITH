"""The wake phrase, "Hey Edith", and how speech-to-text tends to spell it.

One definition for the desktop app and the server. The browser has a copy in
``frontend/src/lib/wake.ts``; ``tests/test_wake.py`` fails if the two differ.

A greeting must come first: plain "Edith" is often heard as "edit", and "edit
this" should never wake it. "Ultron" no longer wakes it, which also ends the
false wakes from "iron throne" and "old ron".
"""

from __future__ import annotations

import re

WAKE_WORD = "Hey EDITH"  # as shown on screen; matching ignores case
# Greetings speech-to-text writes before the name ("hay" is a common mishearing).
GREETING = r"(hey|hi|hay|okay|ok)"
# How speech-to-text spells "Edith" after a greeting. "edit" is safe only here.
NAME = r"(edith|edyth|edythe|eadith|eddith|edit)"
PATTERN = GREETING + r"\W*" + NAME

# Detection: the wake phrase anywhere in what was heard.
WAKE_ANY = re.compile(r"\b" + PATTERN + r"\b", re.I)
# Cleanup: drop a leading wake phrase, or a bare "Edith" (but never "edit").
WAKE_PREFIX = re.compile(r"^\W*(" + PATTERN + r"|edith)\b\W*", re.I)


def heard_wake(text: str) -> bool:
    """True when ``text`` contains the wake phrase."""
    return bool(WAKE_ANY.search(text or ""))


def strip_wake(text: str) -> str:
    """``text`` without a leading wake phrase or "Edith"."""
    return WAKE_PREFIX.sub("", text or "").strip()

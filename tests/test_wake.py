"""The "Hey Edith" wake phrase, shared by desktop, server and browser."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from ultron import wake

WAKE_TS = Path(__file__).parents[1] / "frontend" / "src" / "lib" / "wake.ts"


def _ts_const(name: str) -> str:
    match = re.search(rf"export const {name} = '([^']*)';", WAKE_TS.read_text())
    assert match, f"{name} not found in {WAKE_TS}"
    return match.group(1)


def test_browser_and_desktop_use_the_same_spellings():
    # One list everywhere: the backlog bug was desktop and browser drifting apart.
    assert _ts_const("GREETING") == wake.GREETING
    assert _ts_const("NAME") == wake.NAME
    assert _ts_const("WAKE_WORD") == wake.WAKE_WORD


@pytest.mark.parametrize(
    "heard",
    [
        "Hey Edith, what's the weather?",
        " hey, edith.",
        "Okay Edith remind me at six",
        "Hi Edyth, open my mail",
        "Hay Edith what time is it",
        "hey edit what's on my screen",  # Whisper often writes "edit"
        "so, hey Edith, lights off",
    ],
)
def test_the_wake_phrase_wakes_it(heard):
    assert wake.heard_wake(heard)


@pytest.mark.parametrize(
    "heard",
    [
        "Edith",  # a bare name is too easy to hear by mistake
        "edit this file",
        "can you edit the document",
        "they edited it yesterday",
        "Ultron, what's the weather?",  # the old wake word no longer works
        "the iron throne",
        "old ron is here",
        "hey there",
        "",
    ],
)
def test_other_speech_does_not(heard):
    assert not wake.heard_wake(heard)


@pytest.mark.parametrize(
    ("heard", "request_"),
    [
        ("Hey Edith, what's the time?", "what's the time?"),
        ("hey edith what's the time", "what's the time"),
        ("Edith, stop", "stop"),
        ("Okay, Edyth. Lights off.", "Lights off."),
        ("edit my notes", "edit my notes"),  # never strip "edit" without a greeting
        ("what's the time", "what's the time"),
    ],
)
def test_strip_wake_leaves_the_request(heard, request_):
    assert wake.strip_wake(heard) == request_

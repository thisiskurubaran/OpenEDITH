"""Owner voice lock on the desktop ears: who gets heard, who gets a refusal."""

from __future__ import annotations

from types import SimpleNamespace as NS

import numpy as np
import pytest

d = pytest.importorskip("ultron.ultron_desktop")
from ultron import voice_id  # noqa: E402

OWNER = voice_id.Verdict(True, "owner", 0.6)
STRANGER = voice_id.Verdict(False, "stranger", 0.05)


class Mouth:
    def __init__(self):
        self.said: list = []
        self.lines: list[str] = []
        self.speaking = False
        self.last_spoke = 0.0
        self.echoes: set[str] = set()

    def say(self, text):
        self.lines.append(text)

    def echo(self, heard):
        return heard in self.echoes

    def stop(self):
        pass


class Thread:
    """Runs the target at once, so the test sees what the request did."""

    def __init__(self, target, args=(), **_kw):
        self.target, self.args = target, args

    def start(self):
        self.target(*self.args)


@pytest.fixture
def ears(monkeypatch):
    asked: list[str] = []
    app = NS(
        mouth=Mouth(),
        brain=NS(ask=asked.append),
        s={"pause_s": -1},
        conversing=False,
        states=[],
    )
    app.set_state = app.states.append
    app.asked = asked
    monkeypatch.setattr(d, "open_hud", lambda: app.states.append("hud-opened"))
    monkeypatch.setattr(d.threading, "Thread", Thread)
    now = [0.0]
    monkeypatch.setattr(
        voice_id, "refusals", voice_id.RefusalGate(clock=lambda: now[0])
    )
    e = d.Ears(app)
    e._setup_gate = voice_id.RefusalGate(clock=lambda: now[0])
    e.app, e.now = app, now
    return e


def verdict(monkeypatch, v):
    monkeypatch.setattr(voice_id, "check", lambda audio: v)


AUDIO = np.zeros(16000, np.float32)


def test_owner_is_heard_without_any_refusal(ears, monkeypatch):
    verdict(monkeypatch, OWNER)
    assert ears.owner_spoke(AUDIO, "ultron, lights", wake_word=True)
    assert ears.app.mouth.lines == []


def test_stranger_with_the_wake_word_gets_one_polite_refusal(ears, monkeypatch):
    verdict(monkeypatch, STRANGER)
    assert not ears.owner_spoke(AUDIO, "ultron, read my mail", wake_word=True)
    assert ears.app.mouth.lines == [voice_id.REFUSALS[0]]
    ears.now[0] += 10  # again within 30 s: silence
    assert not ears.owner_spoke(AUDIO, "ultron, read my mail", wake_word=True)
    assert len(ears.app.mouth.lines) == 1
    ears.now[0] += 25
    ears.owner_spoke(AUDIO, "ultron?", wake_word=True)
    assert ears.app.mouth.lines[-1] == voice_id.REFUSALS[1]


def test_stranger_without_the_wake_word_is_ignored_silently(ears, monkeypatch):
    verdict(monkeypatch, STRANGER)
    assert not ears.owner_spoke(AUDIO, "what's on tv", wake_word=False)
    assert ears.app.mouth.lines == []


@pytest.mark.parametrize("reason", ["error", "no_model", "too_short"])
def test_unjudgeable_voice_is_refused(ears, monkeypatch, reason):
    verdict(monkeypatch, voice_id.Verdict(False, reason))
    assert not ears.owner_spoke(AUDIO, "ultron, shut down", wake_word=True)
    assert ears.app.mouth.lines == [voice_id.REFUSALS[0]]


def test_never_refuses_its_own_voice(ears, monkeypatch):
    verdict(monkeypatch, STRANGER)
    ears.app.mouth.speaking = True
    assert not ears.owner_spoke(AUDIO, "ultron online", wake_word=True)
    ears.app.mouth.speaking = False
    ears.app.mouth.echoes.add("ultron online")
    assert not ears.owner_spoke(AUDIO, "ultron online", wake_word=True)
    assert ears.app.mouth.lines == []


def test_before_enrollment_the_wake_word_opens_the_voice_setup(ears, monkeypatch):
    verdict(monkeypatch, voice_id.Verdict(False, "not_enrolled"))
    assert not ears.owner_spoke(AUDIO, "ultron, weather", wake_word=True)
    assert "hud-opened" in ears.app.states
    assert ears.app.mouth.lines == [d.SETUP_PROMPT]


# -- a whole request through _hear ------------------------------------------------


class Stream:
    def read(self, n):
        return np.full((n, 1), 3000, np.int16), False  # loud: "speech"


class STT:
    def __init__(self, text):
        self.text, self.calls = text, 0

    def transcribe(self, audio, **_kw):
        self.calls += 1
        return [NS(text=self.text)], None


def test_strangers_request_never_reaches_speech_to_text_or_the_brain(ears, monkeypatch):
    verdict(monkeypatch, STRANGER)
    stt = STT("ultron, email my boss")
    ears._hear(Stream(), stt, [], 300.0, wake_word=True)
    assert stt.calls == 0 and ears.app.asked == []
    assert ears.app.mouth.lines == [voice_id.REFUSALS[0]]


def test_strangers_yes_is_rejected_silently(ears, monkeypatch):
    # A follow-up (no wake word) while a "yes" is awaited: a stranger's yes is ignored.
    verdict(monkeypatch, STRANGER)
    stt = STT("yes")
    ears._hear(Stream(), stt, [], 300.0, wake_word=False)
    assert stt.calls == 0 and ears.app.asked == [] and ears.app.mouth.lines == []


def test_owners_request_goes_to_the_brain(ears, monkeypatch):
    verdict(monkeypatch, OWNER)
    ears._hear(Stream(), STT("what's the weather"), [], 300.0, wake_word=True)
    assert ears.app.asked == ["what's the weather"]


def test_boot_without_a_voiceprint_asks_for_setup_not_online(monkeypatch):
    said, opened = [], []
    app = NS(
        set_state=lambda _s: None,
        _events=lambda: None,
        ears=NS(run=lambda: None),
        mouth=NS(say=said.append),
    )
    monkeypatch.setattr(d, "ensure_services", lambda: None)
    monkeypatch.setattr(d, "open_hud", lambda: opened.append(1))
    monkeypatch.setattr(d.threading, "Thread", Thread)
    monkeypatch.setattr(voice_id, "enrolled", lambda: False)
    d.UltronApp._boot(app)
    assert said == [d.SETUP_PROMPT] and opened == [1]
    said.clear()
    monkeypatch.setattr(voice_id, "enrolled", lambda: True)
    d.UltronApp._boot(app)
    assert said == ["Edith online."]


# -- the one exemption: a bare stop word stops the speech, from any voice --------


class StoppableMouth(Mouth):
    def __init__(self):
        super().__init__()
        self.stopped = 0

    def stop(self):
        self.stopped += 1


@pytest.mark.parametrize(
    "heard", ["Stop.", " wait ", "Hey Edith, stop!", "shut up", "bas"]
)
def test_any_voice_can_stop_the_speech(ears, monkeypatch, heard):
    monkeypatch.setattr(
        voice_id, "check", lambda a: pytest.fail("stop must not need the voice check")
    )
    ears.app.mouth = StoppableMouth()
    ears.app.mouth.speaking = True
    assert ears.stop_speech(heard)
    assert ears.app.mouth.stopped == 1
    assert ears.app.asked == [] and ears.app.mouth.lines == []


@pytest.mark.parametrize(
    "heard",
    [
        "cancel",  # sounds like cancelling an action: stays locked
        "stop the music and email my boss",  # more than a stop word
        "yes",
        "don't stop",
    ],
)
def test_exemption_covers_only_bare_stop_words(ears, heard):
    ears.app.mouth = StoppableMouth()
    ears.app.mouth.speaking = True
    assert not ears.stop_speech(heard)
    assert ears.app.mouth.stopped == 0


def test_exemption_only_while_speaking_and_never_for_its_own_echo(ears):
    ears.app.mouth = StoppableMouth()
    assert not ears.stop_speech("stop")  # silent: nothing to stop, lock applies
    ears.app.mouth.speaking = True
    ears.app.mouth.echoes.add("Wait.")
    assert not ears.stop_speech("Wait.")  # its own "Wait." heard back
    assert ears.app.mouth.stopped == 0


def test_brain_request_carries_the_desktop_app_key(tmp_path, monkeypatch):
    # The server refuses requests without proof (423); the desktop app has already
    # checked the voice, and proves it is the app with its local key.
    from contextlib import contextmanager

    from ultron import voice_lock

    monkeypatch.setattr(voice_id, "DIR", tmp_path)
    sent = {}

    @contextmanager
    def fake_stream(method, url, **kw):
        sent.update(kw, url=url)
        yield NS(raise_for_status=lambda: None, iter_text=lambda: iter(["Done. "]))

    monkeypatch.setattr(d.httpx, "stream", fake_stream)
    mouth = Mouth()
    mouth.gen = 0
    assert d.Brain(mouth).ask("hi").startswith("Done")
    assert sent["url"].endswith("/v1/ultron/reply/stream")
    assert sent["headers"] == {voice_lock.APP_HEADER: voice_lock.app_key()}
    assert voice_lock.app_ok(sent["headers"][voice_lock.APP_HEADER])


def test_desktop_opens_the_window_when_an_action_waits_for_approval(
    tmp_path, monkeypatch
):
    # A spoken yes can't run a risky action, so the desktop app shows the window
    # where the Approve card is.
    from contextlib import contextmanager

    monkeypatch.setattr(voice_id, "DIR", tmp_path)

    @contextmanager
    def fake_stream(method, url, **kw):
        yield NS(raise_for_status=lambda: None, iter_text=lambda: iter(["Shut down? "]))

    opened = []
    monkeypatch.setattr(d.httpx, "stream", fake_stream)
    monkeypatch.setattr(d, "open_hud", lambda: opened.append(True))
    pending = {"pending": [{"conversation_id": "desktop", "say": "Shut down?"}]}
    monkeypatch.setattr(d.httpx, "get", lambda *a, **k: NS(json=lambda: pending))
    mouth = Mouth()
    mouth.gen = 0
    d.Brain(mouth).ask("shut down the pc")
    assert opened == [True]

    # Nothing waiting (or only another conversation's): the window stays as it is.
    pending["pending"] = [{"conversation_id": "voice", "say": "?"}]
    d.Brain(mouth).ask("hi")
    assert opened == [True]

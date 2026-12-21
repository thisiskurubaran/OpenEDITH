"""Owner voice lock: the PIN, unlock sessions, the on/off switch and the routes
that need the PIN."""

from __future__ import annotations

import json

import numpy as np
import pytest

from ultron import voice_id, voice_lock

PIN = "482916"


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    """A private voiceid folder per test, and no sessions left over."""
    monkeypatch.setattr(voice_id, "DIR", tmp_path / "voiceid")
    monkeypatch.setattr(voice_id, "PRINT", tmp_path / "voiceid" / "owner.npy")
    voice_id._owner.cache_clear()
    voice_lock.end_sessions()
    yield
    voice_id._owner.cache_clear()
    voice_lock.end_sessions()


# -- PIN ---------------------------------------------------------------------------


def test_pin_is_stored_hashed_and_private():
    voice_lock.set_pin(PIN)
    raw = (voice_id.DIR / "pin.json").read_text()
    assert PIN not in raw and set(json.loads(raw)) >= {"salt", "hash"}
    if __import__("os").name != "nt":
        assert (voice_id.DIR / "pin.json").stat().st_mode & 0o777 == 0o600
    voice_lock.check_pin(PIN)  # no error


@pytest.mark.parametrize("bad", ["12345", "1234567890123", "12ab56", "", "48 2916"])
def test_pin_must_be_6_to_12_digits(bad):
    with pytest.raises(voice_lock.PinError):
        voice_lock.set_pin(bad)
    assert not voice_lock.pin_set()


def test_changing_the_pin_needs_the_old_one():
    voice_lock.set_pin(PIN)
    with pytest.raises(voice_lock.PinError):
        voice_lock.set_pin("111111")
    with pytest.raises(voice_lock.PinError):
        voice_lock.set_pin("111111", old_pin := "000000")  # noqa: F841
    voice_lock.set_pin("111111", PIN)
    voice_lock.check_pin("111111")


def test_wrong_pins_lock_out_even_the_right_one(monkeypatch):
    voice_lock.set_pin(PIN)
    for _ in range(voice_lock.MAX_FAILS - 1):
        with pytest.raises(voice_lock.PinError) as e:
            voice_lock.check_pin("000000")
        assert e.value.retry_after is None
    with pytest.raises(voice_lock.PinError) as e:
        voice_lock.check_pin("000000")
    assert e.value.retry_after == voice_lock.LOCKOUT_S
    with pytest.raises(voice_lock.PinError) as e:
        voice_lock.check_pin(PIN)  # right PIN, still locked out
    assert e.value.retry_after
    # The lockout survives a restart (it is in the file) and ends on time.
    later = __import__("time").time() + voice_lock.LOCKOUT_S + 1
    monkeypatch.setattr(voice_lock.time, "time", lambda: later)
    voice_lock.check_pin(PIN)


def test_no_pin_set_means_nothing_unlocks():
    with pytest.raises(voice_lock.PinError):
        voice_lock.unlock("123456")


# -- unlock sessions ----------------------------------------------------------------


def test_pin_opens_a_session_that_expires(monkeypatch):
    voice_lock.set_pin(PIN)
    token = voice_lock.unlock(PIN)
    assert voice_lock.session_ok(token)
    assert not voice_lock.session_ok("forged") and not voice_lock.session_ok(None)
    later = voice_lock.time.monotonic() + voice_lock.SESSION_S + 1
    monkeypatch.setattr(voice_lock.time, "monotonic", lambda: later)
    assert not voice_lock.session_ok(token)


def test_changing_the_pin_or_locking_ends_sessions():
    voice_lock.set_pin(PIN)
    token = voice_lock.unlock(PIN)
    voice_lock.set_pin("222222", PIN)
    assert not voice_lock.session_ok(token)
    token = voice_lock.unlock("222222")
    voice_lock.end_sessions()
    assert not voice_lock.session_ok(token)


# -- on / off -----------------------------------------------------------------------


def test_lock_is_on_by_default_and_only_the_pin_turns_it_off():
    voice_lock.set_pin(PIN)
    assert voice_lock.lock_on()
    with pytest.raises(voice_lock.PinError):
        voice_lock.set_lock(False)
    with pytest.raises(voice_lock.PinError):
        voice_lock.set_lock(False, "000000")
    assert voice_lock.lock_on()
    voice_lock.set_lock(False, PIN)
    assert not voice_lock.lock_on()
    voice_lock.set_lock(True)  # turning it back on needs no PIN
    assert voice_lock.lock_on()


def test_lock_off_lets_every_voice_through():
    voice_lock.set_pin(PIN)
    clip = np.zeros(100, np.float32)  # not even judgeable
    assert voice_id.check(clip).reason == "not_enrolled"
    voice_lock.set_lock(False, PIN)
    assert voice_id.check(clip) == voice_id.Verdict(True, "lock_off")


# -- routes -------------------------------------------------------------------------


@pytest.fixture
def client():
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from ultron.server import ultron_brain

    app = FastAPI()
    app.include_router(ultron_brain.ultron_router)
    return TestClient(app, base_url="http://127.0.0.1")


def test_lock_routes(client):
    assert client.get("/v1/ultron/lock").json() == {
        "on": True,
        "pin_set": False,
        "enrolled": False,
    }
    assert client.post("/v1/ultron/lock/pin", json={"pin": "12"}).status_code == 400
    assert client.post("/v1/ultron/lock/pin", json={"pin": PIN}).json() == {
        "pin_set": True
    }
    # Changing it needs the old PIN.
    assert client.post("/v1/ultron/lock/pin", json={"pin": "333333"}).status_code == 401
    assert (
        client.post("/v1/ultron/lock/unlock", json={"pin": "000000"}).status_code == 401
    )
    got = client.post("/v1/ultron/lock/unlock", json={"pin": PIN}).json()
    assert voice_lock.session_ok(got["token"]) and got["expires_in"] == 600
    assert client.post("/v1/ultron/lock/end").json() == {"ended": True}
    assert not voice_lock.session_ok(got["token"])
    assert client.put("/v1/ultron/lock", json={"on": False}).status_code == 401
    assert client.put("/v1/ultron/lock", json={"on": False, "pin": PIN}).json() == {
        "on": False
    }
    assert client.put("/v1/ultron/lock", json={"on": True}).json() == {"on": True}


def test_unlock_route_reports_lockout(client):
    voice_lock.set_pin(PIN)
    for _ in range(voice_lock.MAX_FAILS):
        r = client.post("/v1/ultron/lock/unlock", json={"pin": "000000"})
    assert r.status_code == 429 and r.headers["retry-after"] == "300"


def test_pin_and_lock_switch_only_from_this_pc(client, monkeypatch):
    from ultron import phone_link

    voice_lock.set_pin(PIN)
    monkeypatch.setattr(phone_link, "is_local", lambda headers: False)
    monkeypatch.setattr(phone_link, "verify", lambda key: True)  # a paired phone
    assert (
        client.put("/v1/ultron/lock", json={"on": False, "pin": PIN}).status_code == 403
    )
    assert (
        client.post(
            "/v1/ultron/lock/pin", json={"pin": "999999", "old_pin": PIN}
        ).status_code
        == 403
    )
    # ...but the phone may use the PIN fallback.
    assert client.post("/v1/ultron/lock/unlock", json={"pin": PIN}).status_code == 200


def test_forgetting_or_relearning_the_voice_needs_the_pin(client):
    voice_lock.set_pin(PIN)
    voice_id.DIR.mkdir(parents=True, exist_ok=True)
    np.save(voice_id.PRINT, np.eye(256, dtype=np.float32)[0])
    voice_id._owner.cache_clear()

    assert client.delete("/v1/ultron/voice").status_code == 401
    assert (
        client.delete(
            "/v1/ultron/voice", headers={"X-Ultron-Pin": "000000"}
        ).status_code
        == 401
    )
    assert voice_id.PRINT.exists()
    assert (
        client.post("/v1/ultron/voice", files={"a": ("a.wav", b"x")}).status_code == 401
    )
    assert voice_id.PRINT.exists()
    r = client.delete("/v1/ultron/voice", headers={"X-Ultron-Pin": PIN})
    assert r.json() == {"forgot": True} and not voice_id.PRINT.exists()


def test_forget_my_voice_by_voice_is_refused():
    from ultron.server import ultron_brain

    assert "needs your PIN" in ultron_brain._instant("t", "forget my voice")


def test_enroll_route_refuses_when_the_check_line_does_not_match(client, monkeypatch):
    pytest.importorskip("faster_whisper")
    import io
    import wave

    def wav(secs):
        buf = io.BytesIO()
        with wave.open(buf, "wb") as w:
            w.setnchannels(1), w.setsampwidth(2), w.setframerate(16000)
            w.writeframes(b"\0\0" * int(16000 * secs))
        return buf.getvalue()

    monkeypatch.setattr(voice_id, "ensure_model", lambda: True)
    monkeypatch.setattr(
        voice_id,
        "enroll_verified",
        lambda clips, v: voice_id.Enrollment(False, "no_match", 0.1),
    )
    files = {f"clip{i}": (f"{i}.wav", wav(2)) for i in range(3)}
    files["verify"] = ("v.wav", wav(2))
    r = client.post("/v1/ultron/voice", files=files)
    assert r.status_code == 400 and "check line" in r.json()["detail"]
    assert not voice_id.PRINT.exists()


# -- slice 5: every request needs the owner ------------------------------------------


def test_voice_pass_is_single_use_and_expires(monkeypatch):
    p = voice_lock.issue_pass()
    assert voice_lock.take_pass(p)
    assert not voice_lock.take_pass(p)  # spent
    assert not voice_lock.take_pass("forged") and not voice_lock.take_pass(None)
    p = voice_lock.issue_pass()
    later = voice_lock.time.monotonic() + voice_lock.PASS_S + 1
    monkeypatch.setattr(voice_lock.time, "monotonic", lambda: later)
    assert not voice_lock.take_pass(p)


def test_app_key_is_private_and_stable():
    key = voice_lock.app_key()
    assert key == voice_lock.app_key() and voice_lock.app_ok(key)
    assert not voice_lock.app_ok("guess") and not voice_lock.app_ok(None)
    if __import__("os").name != "nt":
        assert (voice_id.DIR / "app.key").stat().st_mode & 0o777 == 0o600


@pytest.fixture
def brain(client, monkeypatch):
    """/reply with the model replaced: records what reached the assistant."""
    from ultron.server import ultron_brain

    seen = []

    def fake_reply(conversation_id, messages, approve_ok=False):
        seen.append(messages[-1]["content"])
        return "done", False

    monkeypatch.setattr(ultron_brain, "reply", fake_reply)
    return seen


def ask(client, text, **headers):
    return client.post(
        "/v1/ultron/reply",
        json={"messages": [{"role": "user", "content": text}]},
        headers=headers,
    )


def test_typed_or_scripted_request_is_locked(client, brain):
    r = ask(client, "read my email")
    assert r.status_code == 423 and "PIN" in r.json()["detail"]
    assert brain == []  # nothing reached the assistant or a model
    s = client.post("/v1/ultron/reply/stream", json={"messages": []})
    assert s.status_code == 423


def test_pin_unlock_session_lets_requests_in(client, brain):
    voice_lock.set_pin(PIN)
    token = voice_lock.unlock(PIN)
    assert ask(client, "hi", **{"X-Ultron-Unlock": token}).status_code == 200
    assert ask(client, "hi again", **{"X-Ultron-Unlock": token}).status_code == 200
    voice_lock.end_sessions()
    assert ask(client, "hi", **{"X-Ultron-Unlock": token}).status_code == 423
    assert brain == ["hi", "hi again"]


def test_desktop_app_key_lets_requests_in(client, brain):
    key = voice_lock.app_key()
    assert ask(client, "hi", **{"X-Ultron-App": key}).status_code == 200
    assert ask(client, "hi", **{"X-Ultron-App": "wrong"}).status_code == 423


def test_lock_off_lets_requests_in(client, brain):
    voice_lock.set_pin(PIN)
    voice_lock.set_lock(False, PIN)
    assert ask(client, "hi").status_code == 200


def _check(client, monkeypatch, verdict):
    monkeypatch.setattr(voice_id, "check", lambda clip: verdict)
    pcm = np.zeros(16000 * 2, np.int16).tobytes()
    return client.post("/v1/ultron/voice/check?rate=16000", content=pcm).json()


def test_owner_voice_is_accepted_with_a_pass_for_one_request(
    client, brain, monkeypatch
):
    got = _check(client, monkeypatch, voice_id.Verdict(True, "owner", 0.7))
    assert got["owner"] is True and got["pass"]
    assert ask(client, "weather", **{"X-Ultron-Pass": got["pass"]}).status_code == 200
    # The same pass can't be replayed.
    assert ask(client, "weather", **{"X-Ultron-Pass": got["pass"]}).status_code == 423
    assert brain == ["weather"]


@pytest.mark.parametrize(
    "reason", ["stranger", "error", "no_model", "too_short", "not_enrolled"]
)
def test_voice_check_fails_closed(client, brain, monkeypatch, reason):
    # Done-when: stranger refused, model error refused, short audio refused.
    got = _check(client, monkeypatch, voice_id.Verdict(False, reason))
    assert got["owner"] is False and "pass" not in got
    assert got.get("too_short", False) is (reason == "too_short")
    assert ask(client, "send it", **{"X-Ultron-Pass": "made-up"}).status_code == 423
    assert brain == []


def test_voice_check_for_real_fails_closed_when_the_model_breaks(client, monkeypatch):
    # No mock of check(): a broken model inside it must still answer no.
    voice_id.DIR.mkdir(parents=True, exist_ok=True)
    np.save(voice_id.PRINT, np.eye(256, dtype=np.float32)[0])
    voice_id._owner.cache_clear()

    def boom(clip):
        raise RuntimeError("model broke")

    model = voice_id.DIR / "model.onnx"
    model.write_bytes(b"stand-in")
    monkeypatch.setattr(voice_id, "MODEL", model)
    monkeypatch.setattr(voice_id, "embed", boom)
    rng = np.random.default_rng(0)
    pcm = (rng.normal(0, 0.3, 16000 * 2) * 32767).clip(-32768, 32767)
    pcm = pcm.astype(np.int16).tobytes()  # 2 s of loud noise, long enough to judge
    got = client.post("/v1/ultron/voice/check?rate=16000", content=pcm).json()
    assert got == {"owner": False, "score": None, "reason": "error"}
    # A short "yes" is refused outright.
    yes = np.zeros(16000 // 2, np.int16).tobytes()
    got = client.post("/v1/ultron/voice/check?rate=16000", content=yes).json()
    assert got["owner"] is False and got["too_short"] is True


def test_strangers_yes_cannot_approve_a_pending_action(client, monkeypatch):
    # Done-when: a stranger's "yes" is rejected. The owner asked for a send; a
    # stranger says "yes": the check refuses them, and without a pass the yes
    # never reaches the draft.
    import time

    from ultron.server import ultron_brain

    sent = []
    monkeypatch.setattr(
        ultron_brain,
        "_DRAFTS",
        {"voice": {"ts": time.time(), "kind": "pc", "say": "Send it?"}},
    )
    monkeypatch.setattr(
        ultron_brain,
        "reply",
        lambda cid, msgs, ok=False: sent.append(msgs) or ("Sent.", False),
    )
    got = _check(client, monkeypatch, voice_id.Verdict(False, "stranger", 0.05))
    assert got["owner"] is False
    assert (
        ask(client, "yes", **{"X-Ultron-Pass": got.get("pass", "")}).status_code == 423
    )
    assert sent == [] and "voice" in ultron_brain._DRAFTS


# -- slice 6: risky actions need the PIN or a click -----------------------------------


@pytest.fixture
def held(monkeypatch):
    """A risky PC action waiting in the 'voice' conversation, with a fake runner."""
    import sys
    import time
    import types

    from ultron.server import ultron_brain

    ran = []
    mod = types.ModuleType("fake_power")
    mod.execute = lambda action, args: ran.append(action) or "Shutting down."
    monkeypatch.setitem(sys.modules, "fake_power", mod)
    monkeypatch.setattr(ultron_brain, "_modules", lambda: [mod])
    monkeypatch.setattr(ultron_brain, "log_action", lambda *a, **k: None)
    monkeypatch.setattr(
        ultron_brain,
        "_DRAFTS",
        {
            "voice": {
                "ts": time.time(),
                "kind": "pc",
                "mod": "fake_power",
                "say": "I'm about to shut down the PC. Say yes, or cancel.",
                "action": "power",
                "args": {"action": "shutdown"},
            }
        },
    )
    return ran


def _say(client, text, **headers):
    return client.post(
        "/v1/ultron/reply",
        json={
            "conversation_id": "voice",
            "messages": [{"role": "user", "content": text}],
        },
        headers=headers,
    ).json()


def test_owner_voice_yes_alone_does_not_run_a_risky_action(client, held, monkeypatch):
    from ultron.server import ultron_brain

    got = _check(client, monkeypatch, voice_id.Verdict(True, "owner", 0.8))
    r = _say(client, "yes", **{"X-Ultron-Pass": got["pass"]})
    assert r["text"] == ultron_brain.NEEDS_APPROVAL and r["draft_pending"] is True
    assert held == []  # nothing ran: a recording or clone of the voice isn't enough
    assert "voice" in ultron_brain._DRAFTS


def test_desktop_app_yes_alone_does_not_run_it_either(client, held):
    r = _say(client, "yes please", **{"X-Ultron-App": voice_lock.app_key()})
    assert r["draft_pending"] is True and held == []


def test_yes_after_unlocking_with_the_pin_runs_it(client, held):
    voice_lock.set_pin(PIN)
    r = _say(client, "yes", **{"X-Ultron-Unlock": voice_lock.unlock(PIN)})
    assert r == {"text": "Shutting down.", "draft_pending": False} and held == ["power"]


def test_yes_with_the_lock_off_runs_it(client, held):
    voice_lock.set_pin(PIN)
    voice_lock.set_lock(False, PIN)
    assert _say(client, "yes")["text"] == "Shutting down." and held == ["power"]


def test_cancel_by_voice_still_works(client, held, monkeypatch):
    got = _check(client, monkeypatch, voice_id.Verdict(True, "owner", 0.8))
    r = _say(client, "cancel", **{"X-Ultron-Pass": got["pass"]})
    assert r == {"text": "Okay, cancelled.", "draft_pending": False} and held == []


def test_click_approve_runs_it_and_cancel_drops_it(client, held):
    from ultron.server import ultron_brain

    pending = client.get("/v1/ultron/approvals").json()["pending"]
    assert [p["conversation_id"] for p in pending] == ["voice"]
    assert "tap Approve" in pending[0]["say"] and 0 < pending[0]["expires_in"] <= 120
    assert client.post("/v1/ultron/approvals/voice", json={"approve": True}).json() == {
        "text": "Shutting down."
    }
    assert held == ["power"] and ultron_brain._DRAFTS == {}
    # Nothing left: a second click (or a replay) does nothing.
    r = client.post("/v1/ultron/approvals/voice", json={"approve": True})
    assert r.status_code == 404 and held == ["power"]


def test_click_cancel_drops_it(client, held):
    r = client.post("/v1/ultron/approvals/voice", json={"approve": False})
    assert r.json() == {"text": "Okay, cancelled."} and held == []
    assert client.get("/v1/ultron/approvals").json() == {"pending": []}


def test_click_must_be_json_from_this_app(client, held):
    # A form post from another site can't approve (CSRF): JSON and our origin only.
    r = client.post("/v1/ultron/approvals/voice", data={"approve": "true"})
    assert r.status_code in (415, 422) and held == []
    r = client.post(
        "/v1/ultron/approvals/voice",
        json={"approve": True},
        headers={"Origin": "http://evil.example"},
    )
    assert r.status_code == 403 and held == []


def test_expired_actions_are_not_shown_or_approvable(client, held):
    from ultron.server import ultron_brain

    ultron_brain._DRAFTS["voice"]["ts"] -= ultron_brain.PENDING_SECONDS + 1
    assert client.get("/v1/ultron/approvals").json() == {"pending": []}
    assert (
        client.post("/v1/ultron/approvals/voice", json={"approve": True}).status_code
        == 404
    )
    assert held == []


def test_email_draft_needs_the_click_too(client, monkeypatch):
    import time

    from ultron.server import ultron_brain

    sent = []
    monkeypatch.setattr(ultron_brain, "send_email", lambda *a: sent.append(a))
    monkeypatch.setattr(ultron_brain, "log_action", lambda *a, **k: None)
    monkeypatch.setattr(
        ultron_brain,
        "_DRAFTS",
        {"voice": {"ts": time.time(), "to": "a@b.co", "subject": "Hi", "body": "Yo"}},
    )
    r = _say(client, "send it", **{"X-Ultron-App": voice_lock.app_key()})
    assert r["text"] == ultron_brain.NEEDS_APPROVAL and sent == []
    r = client.post("/v1/ultron/approvals/voice", json={"approve": True}).json()
    assert sent == [("a@b.co", "Hi", "Yo")] and "has been sent" in r["text"]

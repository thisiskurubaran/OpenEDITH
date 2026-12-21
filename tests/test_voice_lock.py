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

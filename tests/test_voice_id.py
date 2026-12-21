import numpy as np

from ultron import voice_id


def test_features_and_pass_through_when_off(tmp_path, monkeypatch):
    one_second = np.random.default_rng(0).normal(0, 0.1, 16000).astype(np.float32)
    assert voice_id.fbank(one_second).shape == (98, 80)
    monkeypatch.setattr(voice_id, "PRINT", tmp_path / "none.npy")
    voice_id._owner.cache_clear()
    assert voice_id.is_owner(one_second)  # nobody enrolled: everyone gets through
    voice_id._owner.cache_clear()


def test_model_download_rejects_wrong_file(tmp_path, monkeypatch):
    monkeypatch.setattr(voice_id, "DIR", tmp_path)
    monkeypatch.setattr(voice_id, "MODEL", tmp_path / "m.onnx")
    junk = type("R", (), {"content": b"junk", "raise_for_status": lambda self: None})
    monkeypatch.setattr("httpx.get", lambda *a, **k: junk())
    assert not voice_id.ensure_model()
    assert not voice_id.MODEL.exists() and not list(tmp_path.iterdir())


def test_voice_routes_and_forget_command(tmp_path, monkeypatch):
    import pytest

    pytest.importorskip("faster_whisper")  # the voice extra; CI's base install lacks it
    import io
    import wave

    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from ultron.server import ultron_brain

    monkeypatch.setattr(voice_id, "PRINT", tmp_path / "owner.npy")
    monkeypatch.setattr(voice_id, "ensure_model", lambda: True)
    seen = []

    def fake_enroll(clips, verify_clip):
        seen.append((len(clips), len(verify_clip)))
        np.save(voice_id.PRINT, [1.0])
        return voice_id.Enrollment(True, "saved", 0.9)

    monkeypatch.setattr(voice_id, "enroll_verified", fake_enroll)
    app = FastAPI()
    app.include_router(ultron_brain.ultron_router)
    c = TestClient(app, base_url="http://127.0.0.1")
    assert c.get("/v1/ultron/voice").json() == {
        "enrolled": False,
        "lines": voice_id.LINES,
        "verify_line": voice_id.VERIFY_LINE,
    }

    def wav(secs):
        buf = io.BytesIO()
        with wave.open(buf, "wb") as w:
            w.setnchannels(1), w.setsampwidth(2), w.setframerate(16000)
            w.writeframes(b"\0\0" * int(16000 * secs))
        return buf.getvalue()

    short = {f"clip{i}": (f"{i}.wav", wav(0.5)) for i in range(3)}
    assert c.post("/v1/ultron/voice", files=short).status_code == 400
    good = {f"clip{i}": (f"{i}.wav", wav(2)) for i in range(3)}
    # The check line is required: three lines alone are not saved.
    assert c.post("/v1/ultron/voice", files=good).status_code == 400
    good["verify"] = ("v.wav", wav(2))
    assert c.post("/v1/ultron/voice", files=good).json() == {"enrolled": True}
    assert seen == [(3, 32000)]
    assert (
        c.post(
            "/v1/ultron/voice", files=good, headers={"Origin": "http://evil.com"}
        ).status_code
        == 403
    )
    # Owner voice lock: forgetting the voice needs the PIN, never just a voice command.
    assert "needs your PIN" in ultron_brain._instant("t", "Ultron, forget my voice.")
    assert voice_id.PRINT.exists()
    assert "voice setup" in ultron_brain._instant("t", "Ultron, learn my voice.")


def test_voice_check_takes_raw_pcm(tmp_path, monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from ultron.server import ultron_brain

    monkeypatch.setattr(voice_id, "PRINT", tmp_path / "owner.npy")
    voice_id._owner.cache_clear()
    app = FastAPI()
    app.include_router(ultron_brain.ultron_router)
    c = TestClient(app, base_url="http://127.0.0.1")
    pcm = np.zeros(48000 * 2, np.int16).tobytes()  # 2 s at 48 kHz
    url = "/v1/ultron/voice/check?rate=48000"
    assert c.post(url, content=pcm).json() == {"owner": True, "score": None}
    monkeypatch.setattr(voice_id, "active", lambda: True)
    got = []
    monkeypatch.setattr(voice_id, "score", lambda clip: got.append(len(clip)) or 0.1)
    assert c.post(url, content=pcm).json()["owner"] is False
    assert got == [32000]  # resampled to 16 kHz
    voice_id._owner.cache_clear()


def test_short_clip_cannot_answer_a_pending_yes(monkeypatch):
    # #81: a "yes" too short to judge passes normally, but not while a send/post/PC
    # action waits for one: then a stranger's "yes" would run it.
    import time

    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from ultron.server import ultron_brain

    monkeypatch.setattr(voice_id, "active", lambda: True)
    monkeypatch.setattr(voice_id, "score", lambda clip: None)  # too short to judge
    monkeypatch.setattr(ultron_brain, "_DRAFTS", {})
    app = FastAPI()
    app.include_router(ultron_brain.ultron_router)
    c = TestClient(app, base_url="http://127.0.0.1")
    url = "/v1/ultron/voice/check?rate=16000"
    yes = np.zeros(16000 // 2, np.int16).tobytes()  # half a second

    assert c.post(url, content=yes).json() == {"owner": True, "score": None}
    ultron_brain._DRAFTS["voice"] = {"ts": time.time(), "kind": "pc", "say": "?"}
    got = c.post(url, content=yes).json()
    assert got == {"owner": False, "score": None, "too_short": True}
    assert c.post(url, content=b"").json()["owner"] is False  # nothing to judge at all
    # An expired question no longer holds anything back.
    ultron_brain._DRAFTS["voice"]["ts"] = time.time() - ultron_brain.PENDING_SECONDS - 1
    assert c.post(url, content=yes).json()["owner"] is True
    # A voice the model can judge still decides on its score.
    ultron_brain._DRAFTS["voice"]["ts"] = time.time()
    monkeypatch.setattr(voice_id, "score", lambda clip: 0.5)
    assert c.post(url, content=yes).json()["owner"] is True


def test_voice_check_stops_reading_when_upload_exceeds_limit(monkeypatch):
    import asyncio

    import pytest
    from fastapi import HTTPException

    from ultron.server import ultron_brain

    monkeypatch.setattr(voice_id, "active", lambda: True)

    class OversizedRequest:
        headers = {"host": "127.0.0.1"}

        async def stream(self):
            # One chunk already exceeds the 30-second limit at 8 kHz.
            yield b"\\0" * (8000 * 2 * 30 + 1)
            raise AssertionError("The endpoint continued reading an oversized body")

    with pytest.raises(HTTPException) as exc_info:
        asyncio.run(ultron_brain.ultron_voice_check(OversizedRequest(), rate=8000))

    assert exc_info.value.status_code == 413


def test_cached_model_is_replaced_when_checksum_is_invalid(tmp_path, monkeypatch):
    import hashlib

    payload = b"valid model bytes"
    monkeypatch.setattr(voice_id, "DIR", tmp_path)
    monkeypatch.setattr(voice_id, "MODEL", tmp_path / "model.onnx")
    monkeypatch.setattr(voice_id, "SHA256", hashlib.sha256(payload).hexdigest())
    voice_id.MODEL.write_bytes(b"corrupt cached model")

    response = type(
        "R",
        (),
        {"content": payload, "raise_for_status": lambda self: None},
    )()
    calls = []
    monkeypatch.setattr("httpx.get", lambda *a, **k: calls.append((a, k)) or response)

    assert voice_id.ensure_model()
    assert voice_id.MODEL.read_bytes() == payload
    assert len(calls) == 1
    assert not voice_id.MODEL.with_suffix(".part").exists()


def test_cached_model_with_valid_checksum_is_reused(tmp_path, monkeypatch):
    import hashlib

    payload = b"already verified model"
    monkeypatch.setattr(voice_id, "DIR", tmp_path)
    monkeypatch.setattr(voice_id, "MODEL", tmp_path / "model.onnx")
    monkeypatch.setattr(voice_id, "SHA256", hashlib.sha256(payload).hexdigest())
    voice_id.MODEL.write_bytes(payload)

    def unexpected_download(*args, **kwargs):
        raise AssertionError("A valid cached model should not be downloaded again")

    monkeypatch.setattr("httpx.get", unexpected_download)

    assert voice_id.ensure_model()
    assert voice_id.MODEL.read_bytes() == payload


# -- Owner voice lock: check() fails closed -------------------------------------------

import pytest  # noqa: E402

OWNER_VEC = np.eye(256, dtype=np.float32)[0]
STRANGER_VEC = np.eye(256, dtype=np.float32)[1]


def _clip(seconds: float, sign: float = 1.0) -> np.ndarray:
    """Steady 'speech' (every 20 ms frame is loud); its sign tells the fake model
    whose voice it is: positive = owner, negative = stranger."""
    rng = np.random.default_rng(int(seconds * 10))
    return (sign * (0.2 + np.abs(rng.normal(0, 0.05, int(16000 * seconds))))).astype(
        np.float32
    )


@pytest.fixture
def lock(tmp_path, monkeypatch):
    """An enrolled owner, a present model file and a fake speaker model."""
    monkeypatch.setattr(voice_id, "DIR", tmp_path)
    monkeypatch.setattr(voice_id, "MODEL", tmp_path / "model.onnx")
    monkeypatch.setattr(voice_id, "PRINT", tmp_path / "owner.npy")
    voice_id.MODEL.write_bytes(b"model")
    monkeypatch.setattr(
        voice_id, "embed", lambda a: OWNER_VEC if a.mean() > 0 else STRANGER_VEC
    )
    np.save(voice_id.PRINT, OWNER_VEC)
    voice_id._owner.cache_clear()
    yield
    voice_id._owner.cache_clear()


def test_lock_accepts_the_owner(lock):
    v = voice_id.check(_clip(2.0))
    assert v.owner and v.reason == "owner" and v.score == pytest.approx(1.0)


def test_lock_refuses_a_stranger(lock):
    v = voice_id.check(_clip(2.0, sign=-1))
    assert not v.owner and v.reason == "stranger"


def test_lock_refuses_when_the_model_errors(lock, monkeypatch):
    def broken(_audio):
        raise RuntimeError("onnxruntime crashed")

    monkeypatch.setattr(voice_id, "embed", broken)
    v = voice_id.check(_clip(2.0))
    assert not v.owner and v.reason == "error"


def test_lock_refuses_when_the_model_is_missing(lock):
    voice_id.MODEL.unlink()
    v = voice_id.check(_clip(2.0))
    assert not v.owner and v.reason == "no_model"


def test_lock_refuses_audio_too_short_to_score(lock):
    for clip in (_clip(0.5), np.zeros(0, np.float32), np.zeros(32000, np.float32)):
        v = voice_id.check(clip)
        assert not v.owner and v.reason == "too_short"


def test_lock_rejects_a_strangers_yes(lock):
    # A stranger answering a pending "yes": a short one can't be scored, a longer
    # one scores as a stranger. Neither may approve anything.
    assert voice_id.check(_clip(0.4, sign=-1)).owner is False
    assert voice_id.check(_clip(1.5, sign=-1)).owner is False


def test_lock_refuses_everyone_before_enrollment(lock):
    voice_id.PRINT.unlink()
    voice_id._owner.cache_clear()
    v = voice_id.check(_clip(2.0))
    assert not v.owner and v.reason == "not_enrolled"


def test_enrollment_saves_only_after_the_check_line_matches(lock):
    voice_id.PRINT.unlink()
    voice_id._owner.cache_clear()
    lines = [_clip(2.0) for _ in voice_id.LINES]

    got = voice_id.enroll_verified(lines, _clip(2.0, sign=-1))  # someone else verified
    assert (got.saved, got.reason) == (False, "no_match")
    assert not voice_id.PRINT.exists()

    got = voice_id.enroll_verified(lines, _clip(0.5))  # check line too short
    assert (got.saved, got.reason) == (False, "too_short")
    assert not voice_id.PRINT.exists()

    got = voice_id.enroll_verified(lines, _clip(2.0))
    assert (got.saved, got.reason) == (True, "saved")
    assert voice_id.check(_clip(2.0)).owner


def test_failed_reenrollment_keeps_the_old_voiceprint(lock):
    before = voice_id.PRINT.read_bytes()
    lines = [_clip(2.0, sign=-1) for _ in voice_id.LINES]
    assert not voice_id.enroll_verified(lines, _clip(2.0)).saved
    assert voice_id.PRINT.read_bytes() == before


@pytest.mark.skipif(__import__("os").name == "nt", reason="POSIX file modes")
def test_voiceprint_is_private_to_this_user(lock):
    voice_id.PRINT.unlink()
    voice_id._owner.cache_clear()
    assert voice_id.enroll_verified([_clip(2.0)] * 3, _clip(2.0)).saved
    assert voice_id.PRINT.stat().st_mode & 0o777 == 0o600
    assert voice_id.DIR.stat().st_mode & 0o777 == 0o700


def test_enrollment_lines_include_the_wake_word():
    assert all("Hey Edith" in line for line in [*voice_id.LINES, voice_id.VERIFY_LINE])


def test_refusal_is_said_at_most_once_every_30_seconds():
    now = [1000.0]
    gate = voice_id.RefusalGate(clock=lambda: now[0])
    first = gate.line()
    assert first in voice_id.REFUSALS
    now[0] += 10
    assert gate.line() is None
    now[0] += 21  # 31 s after the first
    second = gate.line()
    assert second in voice_id.REFUSALS and second != first

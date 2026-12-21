"""Voice identification: Ultron answers only its owner's voice.

On first start (or "learn my voice") the owner talks three times; Ultron keeps
a voiceprint (the average speaker embedding) in ~/.openjarvis/voiceid/. After that
every utterance is compared with it, and other voices (its own echo, the TV,
other people) are ignored.

Model: WeSpeaker ResNet34 trained on VoxCeleb (CC BY 4.0), run with onnxruntime.
Input is 80-band Kaldi-style log-mel filterbanks, computed here with numpy.

Two ways to ask "is this the owner?":
- ``check()`` (the owner voice lock): fails closed. No voiceprint, no model, a
  model error or a clip too short to score all mean "don't act", with a reason.
- ``is_owner()`` (upstream): fails open. Kept only until every caller has moved
  to ``check()``.

The voiceprint stays on this PC (owner-only file permissions); it is never sent
anywhere or stored in the repo.
"""

from __future__ import annotations

import logging
import os
import threading
import time
from dataclasses import dataclass
from functools import lru_cache
from typing import Literal

import numpy as np

from ultron.core.paths import get_config_dir

log = logging.getLogger("ultron.voice_id")
DIR = get_config_dir() / "voiceid"
MODEL = DIR / "voxceleb_resnet34_LM.onnx"
PRINT = DIR / "owner.npy"
# Owner scored 0.36-0.54 live (enrolled in the window, heard by the desktop mic);
# other voices ~0.1. ponytail: one global threshold; tune with ULTRON_VOICE_ID.
THRESHOLD = float(os.environ.get("ULTRON_VOICE_ID", "0.3"))
MIN_SECONDS = 0.8  # shorter clips ("yes", "stop") can't be judged: let them through
SR = 16000
# Read-aloud lines for learning a voice, like phone assistants use.
# Each includes the wake word, so the voiceprint knows how the owner says it.
LINES = [
    "Hey Edith, what's the weather like today?",
    "Hey Edith, open my email and read the latest message.",
    "Hey Edith, set a timer for ten minutes and remind me to stretch.",
]
# Read once more after LINES: scored against the new voiceprint before it is saved.
VERIFY_LINE = "Hey Edith, this is my voice, please remember it."
# What a stranger hears after the wake word: short, polite, nothing personal.
REFUSALS = (
    "Sorry, I only take requests from my owner.",
    "I don't recognise your voice, so I can't help with that.",
)
REFUSAL_GAP_S = 30.0  # refuse out loud at most this often


@lru_cache(maxsize=1)
def _mel_bank() -> np.ndarray:
    """Kaldi's 80 triangular mel filters over 256 FFT bins (20 Hz to 8 kHz)."""

    def mel(f):
        return 1127.0 * np.log(1.0 + np.asarray(f) / 700.0)

    edges = np.linspace(mel(20.0), mel(SR / 2), 82)
    bins = mel(np.arange(256) * SR / 512)
    lo, mid, hi = edges[:-2, None], edges[1:-1, None], edges[2:, None]
    up = (bins - lo) / (mid - lo)
    down = (hi - bins) / (hi - mid)
    return np.maximum(0.0, np.minimum(up, down))  # (80, 256)


def fbank(audio: np.ndarray) -> np.ndarray:
    """(frames, 80) log-mel features, mean-normalized, like Kaldi/WeSpeaker."""
    x = audio.astype(np.float64) * 32768.0
    n = 1 + (len(x) - 400) // 160
    frames = x[np.arange(400)[None, :] + 160 * np.arange(n)[:, None]]
    frames -= frames.mean(axis=1, keepdims=True)
    frames[:, 1:] -= 0.97 * frames[:, :-1].copy()
    frames[:, 0] *= 0.03
    window = (0.5 - 0.5 * np.cos(2 * np.pi * np.arange(400) / 399)) ** 0.85
    power = np.abs(np.fft.rfft(frames * window, 512)) ** 2
    feats = np.log(np.maximum(power[:, :256] @ _mel_bank().T, 1.19e-7))
    return (feats - feats.mean(axis=0)).astype(np.float32)


URL = (
    "https://huggingface.co/Wespeaker/wespeaker-voxceleb-resnet34-LM"
    "/resolve/main/voxceleb_resnet34_LM.onnx"
)
SHA256 = "7bb2f06e9df17cdf1ef14ee8a15ab08ed28e8d0ef5054ee135741560df2ec068"


def ensure_model() -> bool:
    """Ensure the cached model matches its pinned checksum, downloading if needed."""
    import hashlib

    import httpx

    try:
        if MODEL.exists():
            if hashlib.sha256(MODEL.read_bytes()).hexdigest() == SHA256:
                return True
            log.warning(
                "Cached voice model didn't match its checksum; downloading again"
            )
            MODEL.unlink()

        DIR.mkdir(parents=True, exist_ok=True)
        tmp = MODEL.with_suffix(".part")
        r = httpx.get(URL, follow_redirects=True, timeout=120)
        r.raise_for_status()
        tmp.write_bytes(r.content)
        if hashlib.sha256(tmp.read_bytes()).hexdigest() != SHA256:
            tmp.unlink()
            log.warning("Voice model download didn't match its checksum")
            return False
        tmp.replace(MODEL)
        return True
    except Exception as exc:
        log.warning("Voice model download failed: %s", exc)
        return False


@lru_cache(maxsize=1)
def _session():
    import onnxruntime as ort

    return ort.InferenceSession(str(MODEL), providers=["CPUExecutionProvider"])


def embed(audio: np.ndarray) -> np.ndarray:
    """Unit-length 256-number voiceprint of one clip (16 kHz float audio)."""
    out = _session().run(None, {"feats": fbank(audio)[None]})[0][0]
    return out / np.linalg.norm(out)


def _save_print(voiceprint: np.ndarray) -> None:
    """Write the voiceprint readable by this user only (0700 folder, 0600 file)."""
    DIR.mkdir(parents=True, exist_ok=True)
    try:
        DIR.chmod(0o700)
    except OSError:  # e.g. a filesystem without POSIX modes
        pass
    tmp = PRINT.with_name(PRINT.stem + ".part.npy")
    np.save(tmp, voiceprint)
    try:
        tmp.chmod(0o600)
    except OSError:
        pass
    tmp.replace(PRINT)
    _owner.cache_clear()


def enroll(clips: list[np.ndarray]) -> None:
    """Save the owner's voiceprint: the average of a few clips of them talking."""
    mean = np.mean([embed(c) for c in clips], axis=0)
    _save_print(mean / np.linalg.norm(mean))


@dataclass(frozen=True)
class Enrollment:
    saved: bool
    reason: Literal["saved", "too_short", "no_match", "no_model", "error"]
    score: float | None = None


def enroll_verified(clips: list[np.ndarray], verify_clip: np.ndarray) -> Enrollment:
    """Learn the owner's voice from ``clips`` (the LINES), then score ``verify_clip``
    (VERIFY_LINE) against it. Saves only if that last one matches; an existing
    voiceprint is left untouched otherwise."""
    if len(clips) < len(LINES) or any(
        _speech_seconds(c) < MIN_SECONDS for c in [*clips, verify_clip]
    ):
        return Enrollment(False, "too_short")
    if not MODEL.exists():
        return Enrollment(False, "no_model")
    try:
        mean = np.mean([embed(c) for c in clips], axis=0)
        candidate = mean / np.linalg.norm(mean)
        s = float(embed(verify_clip) @ candidate)
    except Exception as exc:
        log.warning("Voice enrollment failed: %s", exc)
        return Enrollment(False, "error")
    if s < THRESHOLD:
        log.info(
            "Enrollment check scored %.2f (threshold %.2f): not saved", s, THRESHOLD
        )
        return Enrollment(False, "no_match", s)
    _save_print(candidate)
    return Enrollment(True, "saved", s)


def forget() -> bool:
    """Delete the voiceprint (everyone is heard again). True if there was one."""
    had = PRINT.exists()
    PRINT.unlink(missing_ok=True)
    _owner.cache_clear()
    return had


@lru_cache(maxsize=1)
def _owner() -> np.ndarray | None:
    return np.load(PRINT) if PRINT.exists() else None


def enrolled() -> bool:
    """Has the owner's voice been learned? The lock refuses everything until then."""
    return _owner() is not None


def active() -> bool:
    return MODEL.exists() and _owner() is not None


def _speech_seconds(audio: np.ndarray) -> float:
    """Seconds of actual voice: a short "yes" in a 1.5 s clip is mostly silence, and
    judging the silence rejected the owner. ponytail: 20 ms frames above 15% of the
    loudest frame; a VAD model if this misjudges noisy rooms."""
    frames = audio[: len(audio) // 320 * 320].reshape(-1, 320)
    if not len(frames):
        return 0.0
    rms = np.sqrt((frames.astype(np.float64) ** 2).mean(axis=1))
    return float((rms > 0.15 * rms.max()).sum() * 0.02) if rms.max() > 0 else 0.0


def score(audio: np.ndarray) -> float | None:
    """Similarity to the owner (about -1..1), or None when it can't be judged."""
    if not active() or _speech_seconds(audio) < MIN_SECONDS:
        return None
    return float(embed(audio) @ _owner())


Reason = Literal[
    "owner", "lock_off", "stranger", "not_enrolled", "no_model", "too_short", "error"
]


def lock_off_file():
    """Present when the owner turned the lock off with the PIN (see voice_lock)."""
    return DIR / "lock-off"


@dataclass(frozen=True)
class Verdict:
    """The lock's answer for one utterance. Act on it only when ``owner`` is True."""

    owner: bool
    reason: Reason
    score: float | None = None


def check(audio: np.ndarray) -> Verdict:
    """Owner voice lock: is this clearly the owner speaking? Fails closed: anything
    that can't be judged (no voiceprint yet, model missing or broken, a clip too
    short to score) is refused, with the reason. With the lock turned off (PIN
    only, see voice_lock) every voice is heard."""
    try:
        if lock_off_file().exists():
            return Verdict(True, "lock_off")
        if _owner() is None:
            return Verdict(False, "not_enrolled")
        if not MODEL.exists():
            return Verdict(False, "no_model")
        if _speech_seconds(audio) < MIN_SECONDS:
            return Verdict(False, "too_short")
        s = float(embed(audio) @ _owner())
    except Exception as exc:
        log.warning("Voice lock check failed: %s", exc)
        return Verdict(False, "error")
    log.info("Voice lock score %.2f (threshold %.2f)", s, THRESHOLD)
    return Verdict(s >= THRESHOLD, "owner" if s >= THRESHOLD else "stranger", s)


class RefusalGate:
    """Speaks the polite refusal at most once every REFUSAL_GAP_S seconds, so a
    stranger (or the TV) saying the wake word over and over doesn't get a stream
    of replies. Thread-safe: the desktop ears and the server share one."""

    def __init__(self, gap: float = REFUSAL_GAP_S, clock=time.monotonic) -> None:
        self._gap, self._clock = gap, clock
        self._last: float | None = None
        self._n = 0
        self._lock = threading.Lock()

    def line(self) -> str | None:
        """The refusal to say now, or None if one was said too recently."""
        with self._lock:
            now = self._clock()
            if self._last is not None and now - self._last < self._gap:
                return None
            self._last = now
            self._n += 1
            return REFUSALS[(self._n - 1) % len(REFUSALS)]


refusals = RefusalGate()


def is_owner(audio: np.ndarray) -> bool:
    """True unless voice ID is on and this clearly isn't the owner speaking.

    Upstream behaviour (fails open); new code uses ``check()``."""
    try:
        s = score(audio)
    except Exception as exc:  # a broken model must never make Ultron deaf
        log.warning("Voice ID failed: %s", exc)
        return True
    if s is not None:
        log.info("Voice ID score %.2f (threshold %.2f)", s, THRESHOLD)
    return s is None or s >= THRESHOLD

"""Owner voice lock: the local PIN, unlock sessions and the lock's on/off switch.

The PIN is the owner's way past the voice check (illness, a noisy room, a broken
mic) and what typed commands use. It also guards the lock itself: re-learning
the voice, forgetting it and turning the lock off all need the PIN, never just a
voice command.

Storage: ~/.openjarvis/voiceid/pin.json, readable by this user only. Only a salted
scrypt hash is kept, never the PIN. After MAX_FAILS wrong tries the PIN is refused
for LOCKOUT_S seconds (kept in the file, so a restart doesn't reset it).
A correct PIN opens an unlock session for SESSION_S seconds, held in memory only.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import secrets
import threading
import time

from ultron import voice_id

MIN_PIN = 6  # digits
MAX_PIN = 12
MAX_FAILS = 5
LOCKOUT_S = 300
SESSION_S = 600

_lock = threading.Lock()
_sessions: dict[str, float] = {}  # token -> expiry (monotonic)


class PinError(ValueError):
    """The PIN was refused. ``retry_after`` is set while locked out."""

    def __init__(self, message: str, retry_after: int | None = None) -> None:
        super().__init__(message)
        self.retry_after = retry_after


def _pin_file():
    return voice_id.DIR / "pin.json"


def _off_file():
    return voice_id.lock_off_file()


def _read() -> dict:
    try:
        return json.loads(_pin_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _write(data: dict) -> None:
    d = voice_id.DIR
    d.mkdir(parents=True, exist_ok=True)
    try:
        d.chmod(0o700)
    except OSError:
        pass
    tmp = _pin_file().with_suffix(".part")
    tmp.write_text(json.dumps(data), encoding="utf-8")
    try:
        tmp.chmod(0o600)
    except OSError:
        pass
    tmp.replace(_pin_file())


def _hash(pin: str, salt: bytes) -> str:
    return hashlib.scrypt(pin.encode(), salt=salt, n=2**14, r=8, p=1, dklen=32).hex()


def _valid_format(pin: str) -> bool:
    return pin.isdigit() and MIN_PIN <= len(pin) <= MAX_PIN


def pin_set() -> bool:
    return "hash" in _read()


def set_pin(new: str, old: str | None = None) -> None:
    """Set the PIN (first time), or change it (needs the old PIN)."""
    if not _valid_format(new):
        raise PinError(f"The PIN must be {MIN_PIN} to {MAX_PIN} digits.")
    if pin_set():
        if old is None:
            raise PinError("Enter the current PIN to change it.")
        check_pin(old)
    salt = secrets.token_bytes(16)
    with _lock:
        _write({"salt": salt.hex(), "hash": _hash(new, salt), "fails": 0, "until": 0})
    end_sessions()


def check_pin(pin: str | None) -> None:
    """Raise PinError unless ``pin`` is the owner's PIN. Counts wrong tries and
    refuses every try while locked out."""
    with _lock:
        data = _read()
        if "hash" not in data:
            raise PinError("No PIN has been set yet.")
        now = time.time()
        if data.get("until", 0) > now:
            wait = int(data["until"] - now) + 1
            raise PinError(f"Too many wrong PINs. Try again in {wait} seconds.", wait)
        ok = (
            isinstance(pin, str)
            and _valid_format(pin)
            and hmac.compare_digest(
                _hash(pin, bytes.fromhex(data["salt"])), data["hash"]
            )
        )
        if ok:
            if data.get("fails"):
                _write({**data, "fails": 0, "until": 0})
            return
        fails = data.get("fails", 0) + 1
        until = now + LOCKOUT_S if fails >= MAX_FAILS else 0
        _write({**data, "fails": 0 if until else fails, "until": until})
    if until:
        raise PinError(
            f"Too many wrong PINs. Try again in {LOCKOUT_S} seconds.", LOCKOUT_S
        )
    raise PinError("Wrong PIN.")


def unlock(pin: str | None) -> str:
    """Check the PIN and open an unlock session; returns its token."""
    check_pin(pin)
    token = secrets.token_urlsafe(32)
    with _lock:
        now = time.monotonic()
        for t, exp in list(_sessions.items()):
            if exp <= now:
                del _sessions[t]
        _sessions[token] = now + SESSION_S
    return token


def session_ok(token: str | None) -> bool:
    if not token:
        return False
    with _lock:
        exp = _sessions.get(token)
        if exp is None:
            return False
        if exp <= time.monotonic():
            del _sessions[token]
            return False
        return True


def end_sessions() -> None:
    """Lock again: every unlock session ends (also after a PIN change)."""
    with _lock:
        _sessions.clear()


def lock_on() -> bool:
    """Is the owner voice lock on? On by default; only the PIN turns it off."""
    return not _off_file().exists()


def set_lock(on: bool, pin: str | None = None) -> None:
    """Turn the lock on (anyone may: it only makes things safer) or off (needs
    the PIN)."""
    if on:
        _off_file().unlink(missing_ok=True)
    else:
        check_pin(pin)
        voice_id.DIR.mkdir(parents=True, exist_ok=True)
        _off_file().write_text("off\n", encoding="utf-8")
    end_sessions()


# -- who may make a request --------------------------------------------------------
# A spoken request proves the owner's voice with a voice pass: /voice/check hands
# one out for a voice it accepted, and the request that follows spends it. Single
# use and short-lived, so a recording of one check can't be replayed for long.
PASS_S = 60
_passes: dict[str, float] = {}  # token -> expiry (monotonic)


def issue_pass() -> str:
    token = secrets.token_urlsafe(24)
    with _lock:
        now = time.monotonic()
        for t, exp in list(_passes.items()):
            if exp <= now:
                del _passes[t]
        _passes[token] = now + PASS_S
    return token


def take_pass(token: str | None) -> bool:
    """Spend a voice pass: True once per pass, and only before it runs out."""
    if not token:
        return False
    with _lock:
        exp = _passes.pop(token, None)
    return exp is not None and exp > time.monotonic()


def _app_key_file():
    return voice_id.DIR / "app.key"


def app_key() -> str:
    """The desktop app's key, made on first use and readable by this user only.
    The desktop app checks the owner's voice itself (ultron_desktop.Ears), then
    sends this so the server takes its word for it."""
    f = _app_key_file()
    with _lock:
        try:
            key = f.read_text(encoding="utf-8").strip()
            if key:
                return key
        except OSError:
            pass
        key = secrets.token_urlsafe(32)
        voice_id.DIR.mkdir(parents=True, exist_ok=True)
        try:
            voice_id.DIR.chmod(0o700)
        except OSError:
            pass
        tmp = f.with_suffix(".part")
        tmp.write_text(key, encoding="utf-8")
        try:
            tmp.chmod(0o600)
        except OSError:
            pass
        tmp.replace(f)
        return key


def app_ok(key: str | None) -> bool:
    try:
        saved = _app_key_file().read_text(encoding="utf-8").strip()
    except OSError:
        return False
    return bool(key and saved) and hmac.compare_digest(key, saved)


PASS_HEADER = "x-ultron-pass"
UNLOCK_HEADER = "x-ultron-unlock"
APP_HEADER = "x-ultron-app"


def allowed(headers) -> str | None:
    """Why this request may reach the assistant, or None when the lock refuses it.
    Order matters: a voice pass is only spent when nothing else lets it in."""
    if not lock_on():
        return "lock_off"
    if session_ok(headers.get(UNLOCK_HEADER)):
        return "unlocked"
    if app_ok(headers.get(APP_HEADER)):
        return "app"
    if take_pass(headers.get(PASS_HEADER)):
        return "voice"
    return None

"""EDITH desktop control on macOS: real mouse clicks and key presses in any Mac app.

The same tools as desktop_control (Windows): EDITH finds *where* to click with the
macOS Accessibility API (the tree VoiceOver reads: every button's name and its
place on screen), then moves the real mouse there and clicks, like a person would.
Keys and typing are real key events (Quartz), never the clipboard.

macOS asks for one permission first: System Settings > Privacy & Security >
Accessibility, for EDITH (or for the Terminal that runs `edith gui`). Until it is
on, every tool says so instead of acting. desktop_point (clicking by sight) also
needs Screen Recording.

Safety is shared with Windows: risky clicks and key combos are only *prepared*
({"confirm": ...}) and run after the user's "yes", and password fields (marked
secure by macOS itself) are never typed into or sent as a picture.
"""

from __future__ import annotations

import math
import os
import re
import time
from typing import Any, NamedTuple

from ultron.server.desktop_common import (  # noqa: F401 - the same tools as Windows
    _OUTBOUND,
    _RISKY,
    _SEARCH_BOX,
    _SUBMIT_KEYS,
    _TEXT_BOXES,
    NAMES,
    TOOLS,
    _risky_combo,
)

GLIDE = False  # Pilot mode: the pointer flies to its target so the user sees it act

_OWN_BUNDLES = {"com.openedith.desktop"}
_OWN_NAMES = {"EDITH", "openjarvis-desktop", "Open EDITH"}
_NOT_APPS = {
    "Window Server",
    "Dock",
    "Control Center",
    "SystemUIServer",
    "Spotlight",
    "universalAccessAuthWarn",  # macOS's own "allow Accessibility" prompt
}
_BROWSERS = {
    "com.apple.Safari",
    "com.google.Chrome",
    "com.microsoft.edgemac",
    "org.mozilla.firefox",
    "com.brave.Browser",
    "company.thebrowser.Browser",
    "company.thebrowser.dia",
    "com.operasoftware.Opera",
    "com.vivaldi.Vivaldi",
}
# Windows names the model may use, and short names, for the Mac app's own name.
_ALIASES = {
    "edge": "microsoft edge",
    "file explorer": "finder",
    "explorer": "finder",
    "files": "finder",
    "settings": "system settings",
    "control panel": "system settings",
    "notepad": "textedit",
    "teams": "microsoft teams",
    "word": "microsoft word",
    "excel": "microsoft excel",
    "powerpoint": "microsoft powerpoint",
    "outlook": "microsoft outlook",
    "chrome": "google chrome",
    "cmd": "terminal",
    "command prompt": "terminal",
    "powershell": "terminal",
}

# Accessibility roles -> the type names the Windows side uses (and the model knows).
_ROLES = {
    "AXButton": "Button",
    "AXMenuButton": "Button",
    "AXDisclosureTriangle": "Button",
    "AXLink": "Hyperlink",
    "AXMenuItem": "MenuItem",
    "AXPopUpButton": "MenuButton",
    "AXCheckBox": "CheckBox",
    "AXRadioButton": "RadioButton",
    "AXTab": "TabItem",
    "AXTextField": "Edit",
    "AXTextArea": "Edit",
    "AXSearchField": "Edit",
    "AXComboBox": "ComboBox",
    "AXSlider": "Slider",
    "AXHeading": "Heading",
}
_TEXT_ROLES = {"AXStaticText"}
_ATTRS = [
    "AXRole",
    "AXSubrole",
    "AXTitle",
    "AXDescription",
    "AXValue",
    "AXPlaceholderValue",
    "AXPosition",
    "AXSize",
    "AXChildren",
    "AXEnabled",
]
_MAX_NODES = 4000  # a busy web page; reading stops here rather than taking seconds
_MAX_S = 3.0
_TTL_S = 15


class _El(NamedTuple):
    name: str
    type: str
    x: int  # screen point to click (centre of the control)
    y: int
    password: bool
    w: int = 0
    h: int = 0


class _Win(NamedTuple):
    pid: int
    ax: Any  # the AXWindow element
    title: str
    app_name: str
    bundle: str
    frame: tuple[int, int, int, int]  # x, y, w, h in screen points

    @property
    def Name(self) -> str:  # noqa: N802 - the Windows side's spelling
        if self.title and self.title != self.app_name:
            return f"{self.title} - {self.app_name}"
        return self.app_name

    @property
    def key(self) -> tuple[int, str]:
        return self.pid, self.title


_CACHE: dict[tuple[int, str], tuple[float, list[_El]]] = {}
_SHOWN: dict[tuple[int, str], list[_El]] = {}


# -- Accessibility helpers ---------------------------------------------------------


def _ax():  # noqa: ANN202
    import ApplicationServices

    return ApplicationServices


def _q():  # noqa: ANN202
    import Quartz

    return Quartz


_ASKED = False


def trusted() -> bool:
    """May this process use Accessibility? Asks macOS to show its own prompt once."""
    global _ASKED
    ax = _ax()
    if ax.AXIsProcessTrusted():
        return True
    if not _ASKED:
        _ASKED = True
        key = getattr(ax, "kAXTrustedCheckOptionPrompt", "AXTrustedCheckOptionPrompt")
        try:
            ax.AXIsProcessTrustedWithOptions({key: True})
        except Exception:  # noqa: BLE001 - only the prompt failed
            pass
    return False


NEEDS_ACCESS = (
    "I need Accessibility permission to use your Mac. Open System Settings, "
    "Privacy & Security, Accessibility, and turn on EDITH (or Terminal, if you "
    "started me with edith gui). Then ask me again."
)


def _get(el: Any, attr: str) -> Any:
    err, value = _ax().AXUIElementCopyAttributeValue(el, attr, None)
    return value if err == 0 else None


def _many(el: Any, attrs: list[str]) -> dict[str, Any]:
    ax = _ax()
    err, values = ax.AXUIElementCopyMultipleAttributeValues(el, attrs, 0, None)
    if err != 0 or values is None:
        return {}
    out = {}
    for name, v in zip(attrs, values, strict=False):
        if v is None:
            continue
        if "AXValue" in type(v).__name__:  # an attribute it doesn't have
            try:
                if ax.AXValueGetType(v) == ax.kAXValueAXErrorType:
                    continue
            except Exception:  # noqa: BLE001
                continue
        out[name] = v
    return out


def _point_of(v: Any) -> tuple[float, float] | None:
    ax = _ax()
    try:
        ok, p = ax.AXValueGetValue(v, ax.kAXValueCGPointType, None)
    except Exception:  # noqa: BLE001
        return None
    return (p.x, p.y) if ok else None


def _size_of(v: Any) -> tuple[float, float] | None:
    ax = _ax()
    try:
        ok, s = ax.AXValueGetValue(v, ax.kAXValueCGSizeType, None)
    except Exception:  # noqa: BLE001
        return None
    return (s.width, s.height) if ok else None


def _text(v: Any) -> str:
    return v.strip() if isinstance(v, str) else ""


def _name(a: dict[str, Any], role: str) -> str:
    """What a person would call the control: its title, else its description;
    a field's typed value is never its name (it could be private)."""
    for key in ("AXTitle", "AXDescription"):
        if t := _text(a.get(key)):
            return t
    if role in ("AXTextField", "AXTextArea", "AXComboBox", "AXSearchField"):
        return _text(a.get("AXPlaceholderValue"))
    return _text(a.get("AXValue"))


# -- windows -----------------------------------------------------------------------


def _bundle(pid: int) -> str:
    from AppKit import NSRunningApplication

    app = NSRunningApplication.runningApplicationWithProcessIdentifier_(pid)
    return str(app.bundleIdentifier() or "") if app is not None else ""


def _on_screen() -> list[dict[str, Any]]:
    """Normal app windows on screen, front to back: (pid, owner name, bounds)."""
    q = _q()
    infos = q.CGWindowListCopyWindowInfo(
        q.kCGWindowListOptionOnScreenOnly | q.kCGWindowListExcludeDesktopElements,
        q.kCGNullWindowID,
    )
    out = []
    for i in infos or []:
        if i.get("kCGWindowLayer", 1) != 0:
            continue
        owner = str(i.get("kCGWindowOwnerName", ""))
        pid = int(i.get("kCGWindowOwnerPID", 0))
        if owner in _NOT_APPS or owner in _OWN_NAMES or pid == os.getpid():
            continue
        out.append(
            {"pid": pid, "owner": owner, "title": str(i.get("kCGWindowName", ""))}
        )
    return out


def _wants(app: str) -> list[str]:
    """What *app* may be called on a Mac: as asked, and its Mac name ("edge" ->
    "microsoft edge"), so "teams" finds Microsoft Teams and other Teams apps."""
    want = app.strip().lower()
    return [w for w in dict.fromkeys([want, _ALIASES.get(want, want)]) if w]


def _matches(name: str, wants: list[str]) -> bool:
    name = name.lower()
    return bool(name) and any(w in name or (len(name) > 2 and name in w) for w in wants)


def _pick(windows: list[dict[str, Any]], app: str) -> list[int]:
    """Pids to look in for *app*, best first: the app's own name, then any app whose
    name is part of what was asked ("GitHub - Safari"), then every app (by title)."""
    wants = _wants(app)
    pids: list[int] = []

    def add(pid: int) -> None:
        if pid not in pids:
            pids.append(pid)

    if not wants:
        for w in windows[:1]:
            add(w["pid"])
        return pids
    for w in windows:
        if w["owner"].lower() in wants:
            add(w["pid"])
    for w in windows:
        if _matches(w["owner"], wants):
            add(w["pid"])
    for w in windows:
        add(w["pid"])
    return pids


def _ax_window(pid: int, app: str) -> _Win | None:
    ax = _ax()
    app_el = ax.AXUIElementCreateApplication(pid)
    ax.AXUIElementSetMessagingTimeout(app_el, 1.5)
    # Chromium and Electron apps (Chrome, Edge, Teams, Slack) only show their page
    # to Accessibility once asked; harmless where it isn't supported.
    ax.AXUIElementSetAttributeValue(app_el, "AXManualAccessibility", True)
    name = _text(_get(app_el, "AXTitle"))
    wins = [
        w
        for w in (_get(app_el, "AXWindows") or [])
        if not _get(w, "AXMinimized") and _get(w, "AXRole") == "AXWindow"
    ]
    if not wins:
        return None
    wants = _wants(app)
    owner_asked = _matches(name, wants)
    chosen = None
    if wants:
        for w in wins:  # a window whose title was asked for ("GitHub - Safari")
            if _matches(_text(_get(w, "AXTitle")), wants):
                chosen = w
                break
        if chosen is None and not owner_asked:
            return None  # this app isn't what was asked for
    if chosen is None:
        focused = _get(app_el, "AXFocusedWindow") or _get(app_el, "AXMainWindow")
        chosen = focused if focused in wins else wins[0]
    pos = _point_of(_get(chosen, "AXPosition")) or (0, 0)
    size = _size_of(_get(chosen, "AXSize")) or (0, 0)
    return _Win(
        pid,
        chosen,
        _text(_get(chosen, "AXTitle")),
        name or "the app",
        _bundle(pid),
        (int(pos[0]), int(pos[1]), int(size[0]), int(size[1])),
    )


def _window(app: str) -> _Win | None:
    """The window for *app* (an app name, a window title, or empty for the window in
    front that isn't EDITH's own)."""
    for pid in _pick(_on_screen(), app):
        if _bundle(pid) in _OWN_BUNDLES:
            continue
        win = _ax_window(pid, app)
        if win is not None:
            return win
    return None


def app_window(app: str) -> _Win | None:
    return _window(app)


def focus(win: _Win) -> bool:
    """Bring the window and its app to the front."""
    ax = _ax()
    app_el = ax.AXUIElementCreateApplication(win.pid)
    ax.AXUIElementSetAttributeValue(app_el, "AXFrontmost", True)
    ax.AXUIElementPerformAction(win.ax, "AXRaise")
    ax.AXUIElementSetAttributeValue(win.ax, "AXMain", True)
    try:
        from AppKit import NSApplicationActivateIgnoringOtherApps, NSRunningApplication

        ra = NSRunningApplication.runningApplicationWithProcessIdentifier_(win.pid)
        if ra is not None:
            ra.activateWithOptions_(NSApplicationActivateIgnoringOtherApps)
    except Exception:  # noqa: BLE001 - the Accessibility way above already asked
        pass
    for _ in range(10):
        if _get(app_el, "AXFrontmost"):
            return True
        time.sleep(0.05)
    return bool(_get(app_el, "AXFrontmost"))


# -- reading a window --------------------------------------------------------------


def _walk(win: _Win, unnamed: bool = False) -> tuple[list[_El], list[str]]:
    """Controls (in page order) and visible text of a window."""
    x0, y0, ww, wh = win.frame
    els: list[_El] = []
    texts: list[str] = []
    stack = [win.ax]
    seen = 0
    start = time.monotonic()
    while stack and seen < _MAX_NODES and time.monotonic() - start < _MAX_S:
        el = stack.pop()
        seen += 1
        a = _many(el, _ATTRS)
        role = str(a.get("AXRole") or "")
        subrole = str(a.get("AXSubrole") or "")
        kids = a.get("AXChildren") or []
        stack.extend(reversed(list(kids)))
        if role not in _ROLES and role not in _TEXT_ROLES:
            continue
        pos, size = _point_of(a.get("AXPosition")), _size_of(a.get("AXSize"))
        if not pos or not size or size[0] < 2 or size[1] < 2:
            continue
        cx, cy = pos[0] + size[0] / 2, pos[1] + size[1] / 2
        if not (x0 <= cx <= x0 + ww and y0 <= cy <= y0 + wh):
            continue  # scrolled out of view
        name = _name(a, role)
        if role in _TEXT_ROLES:
            if name and len(name) > 1 and name not in texts:
                texts.append(name[:120])
            continue
        if not name and not unnamed:
            continue
        kind = "Edit" if subrole == "AXSearchField" else _ROLES[role]
        els.append(
            _El(
                name,
                kind,
                int(cx),
                int(cy),
                subrole == "AXSecureTextField",
                int(size[0]),
                int(size[1]),
            )
        )
    return els, texts


def _snapshot(win: _Win, fresh: bool = False, unnamed: bool = False) -> list[_El]:
    now = time.time()
    if not fresh and not unnamed:
        got = _CACHE.get(win.key)
        if got and now - got[0] < _TTL_S:
            return got[1]
    els, _ = _walk(win, unnamed=unnamed)
    if not unnamed:
        _CACHE[win.key] = (now, els)
    return els


def _elements(win: _Win, limit: int = 120) -> list[_El]:
    return _snapshot(win, fresh=True)[:limit]


def _texts(win: _Win, limit: int = 15) -> list[str]:
    return _walk(win)[1][:limit]


def _numbered(win: _Win, n: Any) -> tuple[_El | None, str]:
    shown = _SHOWN.get(win.key) or []
    if not isinstance(n, int) or not 1 <= n <= len(shown):
        return None, (
            f"There's no item #{n} in {win.Name}. Use desktop_elements to see what's there."
        )
    want = shown[n - 1]
    # It may have moved since it was listed: find it again by name.
    now = _find(win, want.name) if want.name else None
    return (now or want), ""


def _find(win: _Win, name: str) -> _El | None:
    want = name.lower().strip()
    for fresh in (False, True):
        exact = partial = None
        for el in _snapshot(win, fresh=fresh):
            label = el.name.lower().strip()
            if label == want:
                exact = el
                break
            if want in label and (partial is None or len(label) < len(partial.name)):
                partial = el
        if exact or (partial and fresh):
            return exact or partial
    return None


def _dialogs(win: _Win) -> set[str]:
    """Names of sheets and dialogs open over *win* (a file picker, a prompt)."""
    names = set()
    try:
        for c in _get(win.ax, "AXChildren") or []:
            if _get(c, "AXRole") == "AXSheet":
                names.add(_text(_get(c, "AXTitle")) or "a dialog")
        app_el = _ax().AXUIElementCreateApplication(win.pid)
        for w in _get(app_el, "AXWindows") or []:
            if _get(w, "AXSubrole") in ("AXDialog", "AXSystemDialog"):
                names.add(_text(_get(w, "AXTitle")) or "a dialog")
    except Exception:  # noqa: BLE001 - the window is closing
        return set()
    return names


def _focused(win: _Win) -> Any:
    return _get(_ax().AXUIElementCreateApplication(win.pid), "AXFocusedUIElement")


def _enter_sends(win: _Win) -> str:
    """What pressing Enter here could send or submit: the reason, else "".
    The same rule as on Windows: a text box (not a search or address box) in a
    browser, or in an app showing a Send/Post-style button."""
    f = _focused(win)
    if f is None:
        return ""
    a = _many(
        f, ["AXRole", "AXSubrole", "AXTitle", "AXDescription", "AXPlaceholderValue"]
    )
    role = str(a.get("AXRole") or "")
    if role not in ("AXTextField", "AXTextArea", "AXComboBox"):
        return ""
    if str(a.get("AXSubrole") or "") == "AXSearchField":
        return ""
    name = _name(a, role)
    if _SEARCH_BOX.search(name):
        return ""
    if win.bundle in _BROWSERS:
        return f"the text box “{name[:40]}”" if name else "this text box"
    send = next(
        (
            e.name
            for e in _snapshot(win)
            if e.type not in _TEXT_BOXES and _OUTBOUND.search(e.name)
        ),
        "",
    )
    return f"the “{send[:40]}” button" if send else ""


# -- real input --------------------------------------------------------------------

# US keyboard key codes (Carbon kVK_*).
_KEYCODES = {
    **dict(zip("asdfhgzxcv", [0, 1, 2, 3, 4, 5, 6, 7, 8, 9], strict=True)),
    **dict(zip("bqweryt", [11, 12, 13, 14, 15, 16, 17], strict=True)),
    **dict(zip("123465", [18, 19, 20, 21, 22, 23], strict=True)),
    "=": 24,
    "9": 25,
    "7": 26,
    "-": 27,
    "8": 28,
    "0": 29,
    "]": 30,
    "o": 31,
    "u": 32,
    "[": 33,
    "i": 34,
    "p": 35,
    "l": 37,
    "j": 38,
    "'": 39,
    "k": 40,
    ";": 41,
    "\\": 42,
    ",": 43,
    "/": 44,
    "n": 45,
    "m": 46,
    ".": 47,
    "`": 50,
    "enter": 36,
    "return": 36,
    "tab": 48,
    "space": 49,
    "backspace": 51,
    "esc": 53,
    "escape": 53,
    "delete": 117,  # forward delete, like Windows' Delete
    "del": 117,
    "home": 115,
    "end": 119,
    "pageup": 116,
    "pagedown": 121,
    "left": 123,
    "right": 124,
    "down": 125,
    "up": 126,
    **dict(
        zip(
            [f"f{i}" for i in range(1, 13)],
            [122, 120, 99, 118, 96, 97, 98, 100, 101, 109, 103, 111],
            strict=True,
        )
    ),
}
_FLAGS = {  # kCGEventFlagMask*
    "shift": 1 << 17,
    "ctrl": 1 << 18,
    "control": 1 << 18,
    "alt": 1 << 19,
    "option": 1 << 19,
    "opt": 1 << 19,
    "cmd": 1 << 20,
    "command": 1 << 20,
    "win": 1 << 20,  # the Windows key's place on a Mac keyboard
    "meta": 1 << 20,
}
ESC = 53


def parse_combo(combo: str) -> tuple[int, int]:
    """'cmd+shift+t' -> (key code, modifier flags). Raises ValueError if unknown."""
    keys = [k.strip().lower() for k in combo.split("+") if k.strip()]
    flags, code = 0, None
    for k in keys:
        if k in _FLAGS:
            flags |= _FLAGS[k]
        elif k in _KEYCODES and code is None:
            code = _KEYCODES[k]
        else:
            raise ValueError(f"Unknown key: {k}")
    if code is None:
        raise ValueError(f"No key to press in {combo!r}")
    return code, flags


def _post(ev: Any) -> None:
    q = _q()
    q.CGEventPost(q.kCGHIDEventTap, ev)


def press(combo: str) -> None:
    """Press e.g. 'f12', 'cmd+shift+t' with real key events."""
    q = _q()
    code, flags = parse_combo(combo)
    for down in (True, False):
        ev = q.CGEventCreateKeyboardEvent(None, code, down)
        q.CGEventSetFlags(ev, flags)
        _post(ev)
        time.sleep(0.01)


def type_text(text: str, newline: str = "enter") -> None:
    """Type any Unicode text with real key events (no clipboard involved).
    *newline* is the key a line break becomes: shift+enter where Enter would send."""
    q = _q()
    for i, line in enumerate(text.replace("\r\n", "\n").split("\n")):
        if i:
            press(newline)
        for ch in line:
            code = _KEYCODES.get(ch.lower(), 0)
            for down in (True, False):
                ev = q.CGEventCreateKeyboardEvent(None, code, down)
                q.CGEventSetFlags(ev, 0)
                q.CGEventKeyboardSetUnicodeString(
                    ev, len(ch.encode("utf-16-le")) // 2, ch
                )
                _post(ev)
            time.sleep(0.008)


def cursor_pos() -> tuple[int, int]:
    q = _q()
    p = q.CGEventGetLocation(q.CGEventCreate(None))
    return int(p.x), int(p.y)


def esc_down() -> bool:
    q = _q()
    return bool(q.CGEventSourceKeyState(q.kCGEventSourceStateHIDSystemState, ESC))


def _move(x: float, y: float) -> None:
    q = _q()
    _post(
        q.CGEventCreateMouseEvent(
            None, q.kCGEventMouseMoved, (x, y), q.kCGMouseButtonLeft
        )
    )


def _glide(x: int, y: int) -> None:
    """Fly the pointer to (x, y) on a short arc: 250-450 ms, so the user sees it."""
    from ultron.cursor_render import flight

    p0 = cursor_pos()
    ms = 250 + min(200, math.dist(p0, (x, y)) / 5)
    steps = 30
    for i in range(1, steps + 1):
        _move(*flight(p0, (x, y), i / steps))
        time.sleep(ms / 1000 / steps)


def aim(el: Any) -> None:  # the Windows side draws Pilot's cursor here; none on Mac
    return None


def click_at(x: int, y: int, *, double: bool = False, right: bool = False) -> None:
    """Move the real mouse to screen point (x, y) and click."""
    q = _q()
    if GLIDE:
        _glide(int(x), int(y))
    _move(x, y)
    time.sleep(0.05)
    if right:
        kinds, button = (
            (q.kCGEventRightMouseDown, q.kCGEventRightMouseUp),
            q.kCGMouseButtonRight,
        )
    else:
        kinds, button = (
            (q.kCGEventLeftMouseDown, q.kCGEventLeftMouseUp),
            q.kCGMouseButtonLeft,
        )
    for n in range(1, 3 if double else 2):
        for kind in kinds:
            ev = q.CGEventCreateMouseEvent(None, kind, (x, y), button)
            q.CGEventSetIntegerValueField(ev, q.kCGMouseEventClickState, n)
            _post(ev)
            time.sleep(0.02)
        time.sleep(0.05)


# -- by sight ----------------------------------------------------------------------

_POINT = (
    "Small numbered red tags mark the clickable things in this screenshot of a window. "
    'Which tag number is on: "{t}"? Reply with only the number, or NONE if it isn\'t there.'
)


def _locate(win: _Win, target: str) -> tuple[int, int] | None:
    """Screen point of a described target, by sight: every control gets a numbered
    tag on a picture of this window and a vision model names the tag (as on
    Windows). Only this window's picture is sent, never logged."""
    import base64
    import io

    from PIL import ImageDraw, ImageFont, ImageGrab

    from ultron.server import vision_mode

    x0, y0, ww, wh = win.frame
    marks = [
        e for e in _snapshot(win, fresh=True, unnamed=True) if e.type != "Heading"
    ][:150]
    focus(win)
    time.sleep(0.3)
    img = ImageGrab.grab(bbox=(x0, y0, x0 + ww, y0 + wh)).convert("RGB")
    k0 = img.width / max(ww, 1)  # Retina: pixels per screen point
    draw, font = ImageDraw.Draw(img), ImageFont.load_default(size=round(15 * k0))
    for n, e in enumerate(marks, 1):
        x, y = (e.x - e.w // 2 - x0) * k0, (e.y - e.h // 2 - y0) * k0
        tw = draw.textlength(str(n), font=font)
        draw.rectangle((x, y, x + tw + 4 * k0, y + 16 * k0), fill=(220, 0, 0))
        draw.text((x + 2 * k0, y), str(n), fill="white", font=font)
    k = min(1.0, 1600 / img.width)
    if k < 1:
        img = img.resize((round(img.width * k), round(img.height * k)))
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=85)
    said = vision_mode.look(
        base64.b64encode(buf.getvalue()).decode(),
        target,
        prompt=_POINT.format(t=target),
        local=False,
        prefer="nano-omni",
    )
    m = re.search(r"\d+", said or "")
    if not m or not 1 <= int(m[0]) <= len(marks):
        return None
    hit = marks[int(m[0]) - 1]
    return hit.x, hit.y


def _point(win: _Win, app: str, args: dict[str, Any]) -> Any:
    target = str(args.get("target", "")).strip()[:200]
    if not target:
        return "Say what to click."
    if any(e.password for e in _snapshot(win, fresh=True)):
        return "A password field is on screen, so I won't send a picture of it. Click it yourself."
    at = _locate(win, target)
    if at is None:
        return f"I looked but couldn't see “{target}” in {win.Name}."
    payload = {
        "name": target,
        "app": app,
        "at": list(at),
        "double": bool(args.get("double")),
        "right": bool(args.get("right")),
    }
    if _RISKY.search(target):
        return {
            "confirm": f"I'm about to click “{target}” in {win.Name}. That may delete, send, buy, "
            "install or change something. Say yes to click it, or cancel.",
            "action": "click",
            "args": payload,
        }
    return execute("click", payload)


# -- tools -------------------------------------------------------------------------


def run(name: str, args: dict[str, Any], said: str) -> Any:  # noqa: PLR0911, PLR0912
    if not trusted():
        return NEEDS_ACCESS
    app = str(args.get("app", "") or "")
    if name == "desktop_keys":
        combo = str(args.get("keys", "")).strip().lower().replace(" ", "")
        try:
            parse_combo(combo)
        except ValueError as exc:
            return f"I can't press that: {exc}."
        if _risky_combo(combo):
            return {
                "confirm": f"I'm about to press {combo} in {app or 'the active window'}. That can close or delete "
                "things. Say yes to press it, or cancel.",
                "action": "keys",
                "args": {"keys": combo, "app": app},
            }
        if combo in _SUBMIT_KEYS:
            win = _window(app)
            why = _enter_sends(win) if win is not None else ""
            if why:
                return {
                    "confirm": f"I'm about to press {combo} in {win.Name}. With {why} "
                    "there, that may send, post or submit what's typed. Say yes to "
                    "press it, or cancel.",
                    "action": "keys",
                    "args": {"keys": combo, "app": app},
                }
        return execute("keys", {"keys": combo, "app": app})

    win = _window(app)
    if win is None:
        return f"I can't see a window for {app or 'any app'}. Is it open?"

    if name == "desktop_elements":
        els, texts = _walk(win)
        _CACHE[win.key] = (time.time(), els)
        shown = _SHOWN[win.key] = els[:120]
        items = [f"#{i} {e.type} {e.name[:60]}" for i, e in enumerate(shown, 1)]
        page: dict[str, Any] = {"window": win.Name, "elements": items}
        if texts:
            page["text"] = texts[:15]
        return {"page": page}  # untrusted, like a web page

    if name == "desktop_click":
        if args.get("id") is not None:
            ctrl, why = _numbered(win, args["id"])
            if ctrl is None:
                return why
            target = ctrl.name
        else:
            target = str(args.get("name", "")).strip()[:100]
            ctrl = _find(win, target) if target else None
        if ctrl is None:
            return (
                f"I couldn't find “{target}” in {win.Name}. Try desktop_elements to see "
                "what's there, or desktop_point to find it by sight."
            )
        payload = {
            "name": ctrl.name,
            "app": app,
            "double": bool(args.get("double")),
            "right": bool(args.get("right")),
        }
        if ctrl.type not in _TEXT_BOXES and _RISKY.search(ctrl.name or target):
            return {
                "confirm": f"I'm about to click “{ctrl.name}” in {win.Name}. That may delete, send, buy, install "
                "or change something. Say yes to click it, or cancel.",
                "action": "click",
                "args": payload,
            }
        return execute("click", {**payload, "at": [ctrl.x, ctrl.y]})

    if name == "desktop_point":
        return _point(win, app, args)

    if name == "desktop_type":
        text = str(args.get("text", ""))[:2000]
        field = str(args.get("field", "") or "").strip()
        if re.search(r"pass(word|code)|\bpin\b|otp|cvv|card number", field, re.I):
            return "I don't type passwords, PINs, codes or card numbers. Please type that yourself."
        ctrl = None
        if args.get("id") is not None:
            ctrl, why = _numbered(win, args["id"])
            if ctrl is None:
                return why
            field = ctrl.name
        elif field:
            ctrl = _find(win, field)
            if ctrl is None:
                return f"I couldn't find a field called {field} in {win.Name}."
        if not focus(win):
            return f"macOS wouldn't let me bring {win.Name} to the front."
        if ctrl is not None:
            if ctrl.password:
                return "That's a password field, so I won't type into it. Please type it yourself."
            click_at(ctrl.x, ctrl.y)
            time.sleep(0.1)
        f = _focused(win)
        if f is not None and _get(f, "AXSubrole") == "AXSecureTextField":
            return "The focused field is a password field, so I won't type into it."
        newline = "shift+enter" if "\n" in text and _enter_sends(win) else "enter"
        type_text(text, newline=newline)
        return f"Typed into {field or win.Name}."

    return f"Unknown desktop tool {name}"


def execute(action: str, args: dict[str, Any]) -> str:
    if not trusted():
        return NEEDS_ACCESS
    win = _window(args.get("app", ""))
    if action == "keys":
        if win is not None and not focus(win):
            return f"macOS wouldn't let me bring {win.Name} to the front."
        press(args["keys"])
        return f"Pressed {args['keys']}" + (
            f" in {win.Name}." if win is not None else "."
        )
    if action == "click":
        if win is None:
            return "That window is gone."
        if args.get("at"):
            ctrl = _El(args["name"], "", *args["at"], False)
        else:  # after a "yes": find it again, it may have moved
            ctrl = _find(win, args["name"])
        if ctrl is None:
            return f"“{args['name']}” is no longer there."
        before = [] if GLIDE else [e.name for e in _snapshot(win)]
        dialogs = _dialogs(win)
        focus(win)
        click_at(
            ctrl.x,
            ctrl.y,
            double=args.get("double", False),
            right=args.get("right", False),
        )
        changed = False
        for _ in range(0 if GLIDE else 5):
            time.sleep(0.5)
            changed = [e.name for e in _snapshot(win, fresh=True)] != before
            if changed:
                break
        new = _dialogs(win) - dialogs
        if new:
            return (
                f"Clicked “{ctrl.name}”; a window “{sorted(new)[0]}” opened over it. If "
                "the user didn't ask for that, close it with desktop_keys esc."
            )
        if GLIDE:
            return f"Clicked “{ctrl.name}” in {win.Name}."
        return f"Clicked “{ctrl.name}” in {win.Name}" + (
            "; the page changed. If that was all the user asked, stop and say so."
            if changed
            else ", but nothing on the page changed."
        )
    return f"Unknown desktop action {action}"


if __name__ == "__main__":  # read-only self-check: what's in the front window?
    print("accessibility allowed:", trusted())
    w = _window("")
    print("front window:", w.Name if w else None)
    if w and trusted():
        print([f"{e.type} {e.name}" for e in _elements(w, 20)])

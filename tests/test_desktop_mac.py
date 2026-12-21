"""Desktop control on macOS: the same tools and the same "say yes first" rules as
Windows. Fakes only: nothing here moves the real mouse or presses real keys."""

import pytest

from ultron.server import desktop_mac as m
from ultron.server import pilot_mode, ultron_brain

WINDOWS = [
    {"pid": 1, "owner": "Safari", "title": ""},
    {"pid": 2, "owner": "Rusty Teams", "title": ""},
    {"pid": 3, "owner": "Microsoft Edge", "title": ""},
    {"pid": 4, "owner": "Calculator", "title": ""},
]


def test_pick_finds_apps_by_name_alias_and_part_of_a_name():
    assert m._pick(WINDOWS, "")[0] == 1  # the window in front
    assert m._pick(WINDOWS, "calculator")[0] == 4
    assert m._pick(WINDOWS, "Edge")[0] == 3  # a Windows name for the Mac app
    assert m._pick(WINDOWS, "teams")[0] == 2  # any app with Teams in its name
    assert m._pick(WINDOWS, "GitHub - Safari")[0] == 1  # a window name from Pilot
    assert set(m._pick(WINDOWS, "Notes")) == {1, 2, 3, 4}  # else: look at titles


def test_short_titles_do_not_match_everything():
    assert not m._matches("a", ["microsoft teams"])
    assert m._matches("Teams", ["teams"])


def test_key_combos_use_mac_modifiers():
    code, flags = m.parse_combo("cmd+shift+t")
    assert code == 17 and flags == (1 << 20) | (1 << 17)
    assert m.parse_combo("win+t") == m.parse_combo("cmd+t")
    assert m.parse_combo("enter") == (36, 0)
    with pytest.raises(ValueError):
        m.parse_combo("cmd+nosuchkey")


@pytest.fixture
def mac(monkeypatch):
    """A trusted process with one fake window; records clicks, keys and typing."""
    done: list = []
    win = m._Win(9, object(), "Inbox", "Mail", "com.apple.mail", (0, 0, 800, 600))
    els = [
        m._El("Reply", "Button", 100, 100, False, 40, 20),
        m._El("Delete", "Button", 200, 100, False, 40, 20),
        m._El("Password", "Edit", 300, 300, True, 200, 20),
        m._El("Subject", "Edit", 300, 200, False, 200, 20),
    ]
    monkeypatch.setattr(m, "trusted", lambda: True)
    monkeypatch.setattr(m, "_window", lambda app: win)
    monkeypatch.setattr(m, "_walk", lambda w, unnamed=False: (els, ["Hello"]))
    monkeypatch.setattr(m, "_dialogs", lambda w: set())
    monkeypatch.setattr(m, "_focused", lambda w: None)
    monkeypatch.setattr(m, "focus", lambda w: True)
    monkeypatch.setattr(m, "click_at", lambda x, y, **k: done.append(("click", x, y)))
    monkeypatch.setattr(m, "press", lambda c: done.append(("press", c)))
    monkeypatch.setattr(
        m, "type_text", lambda t, newline="enter": done.append(("type", t))
    )
    monkeypatch.setattr(m, "GLIDE", True)  # Pilot: no waiting to see the page change
    m._CACHE.clear()
    m._SHOWN.clear()
    return done


def test_without_accessibility_it_says_how_to_turn_it_on(monkeypatch):
    monkeypatch.setattr(m, "trusted", lambda: False)
    assert m.run("desktop_elements", {}, "") == m.NEEDS_ACCESS
    assert "Accessibility" in m.NEEDS_ACCESS


def test_elements_are_numbered_like_on_windows(mac):
    page = m.run("desktop_elements", {"app": "Mail"}, "")["page"]
    assert page["window"] == "Inbox - Mail"
    assert page["elements"][0] == "#1 Button Reply"
    assert page["text"] == ["Hello"]


def test_click_by_number_and_by_name(mac):
    m.run("desktop_elements", {}, "")
    assert m.run("desktop_click", {"id": 1}, "").startswith("Clicked “Reply”")
    assert m.run("desktop_click", {"name": "reply"}, "")
    assert mac == [("click", 100, 100), ("click", 100, 100)]


def test_risky_clicks_and_keys_wait_for_a_yes(mac):
    assert "confirm" in m.run("desktop_click", {"name": "Delete"}, "")
    for combo in ("cmd+q", "command+w", "cmd+backspace", "alt+cmd+escape"):
        assert "confirm" in m.run("desktop_keys", {"keys": combo}, ""), combo
    assert mac == []  # nothing was clicked or pressed
    assert (
        m.run("desktop_keys", {"keys": "cmd+t"}, "") == "Pressed cmd+t in Inbox - Mail."
    )
    assert mac == [("press", "cmd+t")]


def test_never_types_into_password_fields(mac):
    m.run("desktop_elements", {}, "")
    assert "password" in m.run("desktop_type", {"id": 3, "text": "x"}, "").lower()
    assert "password" in m.run("desktop_type", {"field": "password", "text": "x"}, "")
    assert m.run("desktop_type", {"id": 4, "text": "Hi"}, "") == "Typed into Subject."
    assert mac == [("click", 300, 200), ("type", "Hi")]


def test_pilot_runs_on_a_mac(monkeypatch):
    monkeypatch.setattr(ultron_brain.sys, "platform", "darwin")
    monkeypatch.delenv("ULTRON_DISABLE_DESKTOP_CONTROL", raising=False)
    assert ultron_brain.desktop_control_enabled()
    assert ultron_brain.desktop_module() is m
    assert "Pilot mode on" in ultron_brain._pilot(True)
    ultron_brain._pilot(False)
    monkeypatch.setattr(pilot_mode.sys, "platform", "darwin")
    assert "cmd+t" in pilot_mode._prompt()
    monkeypatch.setattr(pilot_mode.sys, "platform", "win32")
    assert "cmd+t" not in pilot_mode._prompt()

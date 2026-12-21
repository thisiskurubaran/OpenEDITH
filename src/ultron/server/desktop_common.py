"""What the desktop tools are and which actions need the user's yes: shared by
desktop_control (Windows, UI Automation) and desktop_mac (macOS, Accessibility)."""

from __future__ import annotations

import re

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "desktop_elements",
            "description": "List the buttons, links, menus, fields and section headings visible in a desktop app window "
            "(any app, incl. the browser's own prompts), numbered in page order. Use before desktop_click. The numbers are only ids: "
            "'the first result/video' is the first one under the matching heading, not #1.",
            "parameters": {
                "type": "object",
                "properties": {
                    "app": {
                        "type": "string",
                        "description": "App name, e.g. Edge, File Explorer, Settings, Notepad; empty = the active window",
                    }
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "desktop_click",
            "description": "Really click (with the mouse) an item in a desktop app window: its number "
            "from desktop_elements (id, preferred: exact) or its visible name.",
            "parameters": {
                "type": "object",
                "properties": {
                    "id": {"type": "integer"},
                    "name": {"type": "string"},
                    "app": {"type": "string"},
                    "double": {"type": "boolean"},
                    "right": {"type": "boolean"},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "desktop_point",
            "description": "Last resort, by sight: when what you need isn't in desktop_elements (an icon "
            "without a name, a picture, something only visible) or clicks there do nothing, describe "
            "it and Ultron looks at the window and clicks it.",
            "parameters": {
                "type": "object",
                "properties": {
                    "target": {
                        "type": "string",
                        "description": "What it looks like and where, e.g. 'the heart icon under the video'",
                    },
                    "app": {"type": "string"},
                    "double": {"type": "boolean"},
                    "right": {"type": "boolean"},
                },
                "required": ["target"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "desktop_type",
            "description": "Type text with the real keyboard into a field (its number from desktop_elements "
            "as id, or its name) or the focused field of a desktop app.",
            "parameters": {
                "type": "object",
                "properties": {
                    "text": {"type": "string"},
                    "id": {"type": "integer"},
                    "field": {"type": "string"},
                    "app": {"type": "string"},
                },
                "required": ["text"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "desktop_keys",
            "description": "Press a real key or shortcut in a desktop app, e.g. 'f12', 'ctrl+s', 'ctrl+shift+i', 'enter', 'alt+tab'.",
            "parameters": {
                "type": "object",
                "properties": {"keys": {"type": "string"}, "app": {"type": "string"}},
                "required": ["keys"],
            },
        },
    },
]
NAMES = {t["function"]["name"] for t in TOOLS}

_RISKY = re.compile(
    r"\b(delete|remove|erase|format|uninstall|install|send|post|publish|submit|buy|pay|purchase|order|"
    r"transfer|empty recycle|reset|sign out|log ?out|shut ?down|restart|turn off|allow|grant|accept|agree)\b"
    r"|^close( tab| window)?$",  # the browser's own Close shuts every tab
    re.I,
)
_TEXT_BOXES = {"Edit", "Document", "ComboBox"}
_RISKY_KEYS = {
    "alt+f4",
    "ctrl+w",
    "ctrl+shift+w",
    "shift+delete",
    "delete",
    "ctrl+shift+delete",
    "ctrl+alt+delete",
    "win+l",
    # macOS: Cmd is spelled cmd/command (the "win" key here), Option is alt.
    "win+q",  # quit the app
    "win+w",  # close the window
    "shift+win+w",
    "win+backspace",  # Finder: move to Trash
    "shift+win+backspace",  # empty the Trash
    "shift+alt+win+backspace",
    "alt+win+escape",  # Force Quit
    "ctrl+win+q",  # lock the Mac
    "ctrl+alt+win+eject",
}
# Enter in a message or post box sends it (Ctrl+Enter on X, Enter in chats and comment
# boxes), so the "say yes before Send/Post" rule must cover the keys too, not only
# clicks on a button named Send. Enter elsewhere (Calculator, a search box) stays free.
_SUBMIT_KEYS = {"enter", "return", "ctrl+enter", "ctrl+return"}
_OUTBOUND = re.compile(
    r"\b(send|post|publish|submit|reply|tweet|comment|share|buy|pay|purchase|"
    r"place order|checkout|check out|transfer)\b",
    re.I,
)
_SEARCH_BOX = re.compile(r"search|address|find|filter|url|go to", re.I)


# Spellings press() treats as the same key, so the approval check sees them too.
_KEY_ALIASES = {
    "control": "ctrl",
    "del": "delete",
    "cmd": "win",
    "command": "win",
    "meta": "win",
    "option": "alt",
    "opt": "alt",
}
_MODIFIERS = ("ctrl", "shift", "alt", "win")


# The HUD window's title: "Edith", or "Ultron" from before the rename.
_OWN_TITLES = ("EDITH", "Edith", "Ultron")


def _risky_combo(combo: str) -> bool:
    """Is this a key combo that needs the user's yes? The combo is normalized
    first (aliases like 'control'/'del', modifier order, empty parts), because
    press() accepts 'f4+alt', 'control+w' or 'shift+del' just like the canonical
    spelling, and an exact string match let those skip the confirmation."""
    keys = [
        _KEY_ALIASES.get(k.strip(), k.strip()) for k in combo.split("+") if k.strip()
    ]
    mods = sorted((k for k in keys if k in _MODIFIERS), key=_MODIFIERS.index)
    rest = [k for k in keys if k not in _MODIFIERS]
    return "+".join(mods + rest) in _RISKY_KEYS

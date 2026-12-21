"""EDITH's look: switching between the glasses and the humanoid by voice."""

import pytest

from ultron.server import sentinel_mode, ultron_brain


@pytest.fixture(autouse=True)
def look_file(tmp_path, monkeypatch):
    monkeypatch.setattr(sentinel_mode, "_FILE", tmp_path / "ultron-look.json")


@pytest.mark.parametrize(
    ("said", "look", "reply"),
    [
        ("switch to avatar", "humanoid", "avatar"),
        ("change to humanoid", "humanoid", "avatar"),  # the old name still works
        ("back to the glasses", "orb", "glasses"),
        ("change to glasses look", "orb", "glasses"),
        ("back to the orb", "orb", "glasses"),  # the old name still works
    ],
)
def test_voice_switches_the_look(said, look, reply):
    sentinel_mode.set_look("humanoid" if look == "orb" else "orb")
    assert reply in (ultron_brain._instant("t", said) or "")
    assert sentinel_mode.look() == look


def test_glasses_in_other_requests_do_not_switch_the_look():
    sentinel_mode.set_look("humanoid")
    assert ultron_brain._instant("t", "find my glasses") != "Back to the glasses."
    assert sentinel_mode.look() == "humanoid"

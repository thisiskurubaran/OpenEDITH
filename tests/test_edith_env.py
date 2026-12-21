"""EDITH_* environment variables stand in for the older ULTRON_* names."""

from ultron.edith_env import apply_edith_names


def test_edith_names_are_copied_to_the_old_names():
    env = {"EDITH_PROVIDER": "nvidia", "OTHER": "x"}
    apply_edith_names(env)
    assert env["ULTRON_PROVIDER"] == "nvidia"
    assert "ULTRON_OTHER" not in env


def test_the_edith_name_wins_over_the_old_one():
    env = {"EDITH_PROVIDER": "nvidia", "ULTRON_PROVIDER": "gemini"}
    apply_edith_names(env)
    assert env["ULTRON_PROVIDER"] == "nvidia"


def test_old_names_still_work_alone():
    env = {"ULTRON_PROVIDER": "gemini", "EDITH_": "ignored"}
    apply_edith_names(env)
    assert env == {"ULTRON_PROVIDER": "gemini", "EDITH_": "ignored"}


def test_importing_the_package_applies_them():
    import subprocess
    import sys

    out = subprocess.run(
        [sys.executable, "-c", "import ultron, os; print(os.environ['ULTRON_PORT'])"],
        env={"EDITH_PORT": "8123", "PATH": ""},
        capture_output=True,
        text=True,
        check=True,
    )
    assert out.stdout.strip() == "8123"

"""The jobs and the hooks. No test talks with the real system."""

import json
import plistlib
from dataclasses import replace
from pathlib import Path

import pytest
from factories import make_config

from spigolature import config
from spigolature.config import RefreshConfig
from spigolature.errors import UserError
from spigolature.triggers import apply, hooks, launchd, systemd


@pytest.fixture
def system(monkeypatch):
    """Write down the commands for the system. `refused` has the words of the ones that fail."""

    class Fake(list):
        refused: tuple[str, ...] = ()

    calls = Fake()

    def run(*command):
        calls.append(" ".join(command))
        return not any(word in command for word in calls.refused)

    for module in (launchd, systemd):
        monkeypatch.setattr(module, "system", run)
    monkeypatch.setattr(launchd.time, "sleep", lambda seconds: None)
    return calls


@pytest.fixture(params=["darwin", "linux"])
def platform(request, monkeypatch, system):
    """Run a test on each system."""
    monkeypatch.setattr("sys.platform", request.param)
    return request.param


def settings(daily="08:30", interval=1800, names=("claude", "omp")):
    """Build a config with triggers."""
    at = config.clock("refresh.daily", daily)
    return replace(make_config(), refresh=RefreshConfig(at, interval, names, 600))


def states(found):
    """Return what is on and what changed."""
    return list(found.values())


def apply_all(**changes):
    """Apply a config."""
    return apply.apply(settings(**changes), config.DEFAULT_PATH)


def test_the_first_apply_changes_everything_and_the_second_nothing(platform):
    assert states(apply_all()) == [(True, True)] * 4
    assert states(apply_all()) == [(True, False)] * 4


def test_everything_off_leaves_no_file(platform):
    before = {path for path in Path.home().rglob("*") if path.is_file()}
    apply_all()

    found = apply_all(daily="off", interval=None, names=())

    assert states(found) == [(False, True)] * 4
    left = {path for path in Path.home().rglob("*") if path.is_file()} - before
    assert {path.name for path in left} <= {"settings.json"}


def test_a_system_that_refuses_a_job_gives_an_error(platform, system):
    system.refused = ("bootstrap", "enable")

    with pytest.raises(UserError, match="job_failed"):
        apply_all()


def test_the_job_of_launchd(monkeypatch, system):
    monkeypatch.setattr("sys.platform", "darwin")
    monkeypatch.setenv("PATH", "/opt/bin:/usr/bin")
    apply_all()

    daily, interval = (plistlib.loads(launchd.path(name).read_bytes()) for name in ("daily", "interval"))

    assert daily["StartCalendarInterval"] == {"Hour": 8, "Minute": 30}
    assert daily["ProgramArguments"][1:] == ["-m", "spigolature", "run", "--by", "daily"]
    assert daily["EnvironmentVariables"] == {"PATH": "/opt/bin:/usr/bin"}
    assert interval["StartInterval"] == 1800
    assert "--live" in interval["ProgramArguments"]


def test_the_timers_of_systemd(monkeypatch, system):
    monkeypatch.setattr("sys.platform", "linux")
    monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)
    apply_all()

    assert "OnCalendar=*-*-* 08:30:00\nPersistent=true" in systemd.path("daily", "timer").read_text()
    assert "OnUnitActiveSec=1800" in systemd.path("interval", "timer").read_text()
    assert "-m spigolature run --live --by interval" in systemd.path("interval", "service").read_text()


# ---------------------------------------------------------------- hooks

OTHER = {"matcher": "x", "hooks": [{"type": "command", "command": "other"}]}


def write_claude(content):
    """Write the settings of Claude Code."""
    hooks.claude_path().parent.mkdir(parents=True, exist_ok=True)
    hooks.claude_path().write_text(content)


def test_the_hook_of_claude_code_keeps_the_other_settings():
    before = {"model": "opus", "hooks": {"Stop": [OTHER], "PreToolUse": [OTHER]}, "env": {"A": "è"}}
    write_claude(json.dumps(before))

    hooks.set_claude(True, config.DEFAULT_PATH)
    with_ours = hooks.read_claude()
    hooks.set_claude(False, config.DEFAULT_PATH)

    assert (with_ours["hooks"]["Stop"][0], len(with_ours["hooks"]["Stop"])) == (OTHER, 2)
    command = with_ours["hooks"]["Stop"][1]["hooks"][0]["command"]
    assert command.endswith("-m spigolature run --live --detach --by claude")
    assert hooks.read_claude() == before


def test_settings_that_are_a_link_stay_a_link(tmp_path):
    (tmp_path / "real.json").write_text("{}")
    hooks.claude_path().parent.mkdir(parents=True)
    hooks.claude_path().symlink_to(tmp_path / "real.json")

    hooks.set_claude(True, config.DEFAULT_PATH)

    assert hooks.claude_path().is_symlink()
    assert "spigolature" in (tmp_path / "real.json").read_text()


def test_settings_that_are_not_valid_stay_as_they_are():
    write_claude("{ // a comment")

    with pytest.raises(UserError, match="settings_not_valid"):
        hooks.set_claude(True, config.DEFAULT_PATH)

    assert hooks.claude_path().read_text() == "{ // a comment"


def test_the_hook_has_the_path_of_another_config(tmp_path):
    hooks.set_omp(True, tmp_path / "my config.toml")

    assert json.dumps(str(tmp_path / "my config.toml")) in hooks.omp_path().read_text()


def test_the_status_reads_the_computer_and_not_the_config(platform):
    hooks.set_omp(True, config.DEFAULT_PATH)

    assert apply.status() == {"job_daily": True, "job_interval": True, "hook_claude": False, "hook_omp": True}

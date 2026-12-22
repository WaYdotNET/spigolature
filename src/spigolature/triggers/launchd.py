"""The jobs on macOS."""

import os
import plistlib
import time
from pathlib import Path

from spigolature import state
from spigolature.errors import UserError
from spigolature.files import write_changed
from spigolature.triggers.jobs import Job, system

PREFIX = "io.github.waydotnet.spigolature"
ATTEMPTS = 5


def label(name: str) -> str:
    """Return the name of a job for launchd."""
    return f"{PREFIX}.{name}"


def path(name: str) -> Path:
    """Return the file of a job."""
    return Path.home() / "Library/LaunchAgents" / f"{label(name)}.plist"


def content(job: Job) -> dict:
    """Return the file of a job. The job also runs at the login. launchd has a short PATH, and `gh` is not in it."""
    log = str(state.folder() / "job.log")
    when = {"StartCalendarInterval": {"Hour": job.at.hour, "Minute": job.at.minute}} if job.at else {}
    return {
        "Label": label(job.name),
        "ProgramArguments": list(job.command),
        "EnvironmentVariables": {"PATH": os.environ.get("PATH", "")},
        "RunAtLoad": True,
        "StandardOutPath": log,
        "StandardErrorPath": log,
        **(when or {"StartInterval": job.every}),
    }


def is_on(name: str) -> bool:
    """Tell if launchd has a job."""
    return system("launchctl", "print", f"gui/{os.getuid()}/{label(name)}")


def load(name: str) -> None:
    """Start a job. launchd refuses it for a moment after the old one stops."""
    for _ in range(ATTEMPTS):
        if system("launchctl", "bootstrap", f"gui/{os.getuid()}", str(path(name))):
            return
        time.sleep(1)
    raise UserError("job_failed", name=name)


def install(job: Job) -> bool:
    """Make a job the same as the config, and tell if it changed. A job that is right does not start again."""
    changed = write_changed(path(job.name), plistlib.dumps(content(job)).decode())
    if not changed and is_on(job.name):
        return False
    state.folder().mkdir(parents=True, exist_ok=True)
    system("launchctl", "bootout", f"gui/{os.getuid()}/{label(job.name)}")
    load(job.name)
    return True


def remove(name: str) -> bool:
    """Remove a job, and tell if it was there."""
    if not path(name).exists():
        return False
    system("launchctl", "bootout", f"gui/{os.getuid()}/{label(name)}")
    path(name).unlink()
    return True

"""The jobs on Linux, as timers of the user."""

import os
import shlex
from pathlib import Path

from spigolature.errors import UserError
from spigolature.files import write_changed
from spigolature.triggers.jobs import Job, system

SERVICE = """[Unit]
Description=spigolature: {name}

[Service]
Type=oneshot
Environment="PATH={path}"
ExecStart={command}
"""
TIMER = """[Unit]
Description=spigolature: {name}

[Timer]
{when}

[Install]
WantedBy=timers.target
"""


def unit(name: str) -> str:
    """Return the name of a timer."""
    return f"spigolature-{name}"


def timer(name: str) -> str:
    """Return the name of a timer with its type."""
    return f"{unit(name)}.timer"


def systemctl(*args: str) -> bool:
    """Run a command for the services of the user."""
    return system("systemctl", "--user", *args)


def path(name: str, kind: str) -> Path:
    """Return a file of a job."""
    root = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    return root / "systemd/user" / f"{unit(name)}.{kind}"


def content(job: Job) -> dict[str, str]:
    """Return the two files of a job. In a systemd file, a percent sign is a variable."""
    command = shlex.join(job.command).replace("%", "%%")
    daily = f"OnCalendar=*-*-* {job.at}\nPersistent=true" if job.at else ""
    when = daily or f"OnStartupSec=60\nOnUnitActiveSec={job.every}"
    service = SERVICE.format(name=job.name, path=os.environ.get("PATH", "").replace("%", "%%"), command=command)
    return {"service": service, "timer": TIMER.format(name=job.name, when=when)}


def is_on(name: str) -> bool:
    """Tell if systemd has a timer."""
    return systemctl("is-active", "--quiet", timer(name))


def load(name: str) -> None:
    """Start a timer with its new content, now and at each login."""
    systemctl("daemon-reload")
    if not (systemctl("enable", timer(name)) and systemctl("restart", timer(name))):
        raise UserError("job_failed", name=name)


def install(job: Job) -> bool:
    """Make a timer the same as the config, and tell if it changed."""
    changed = [write_changed(path(job.name, kind), text) for kind, text in content(job).items()]
    if is_on(job.name) and not any(changed):
        return False
    load(job.name)
    return True


def remove(name: str) -> bool:
    """Remove a timer, and tell if it was there."""
    if not path(name, "timer").exists():
        return False
    systemctl("disable", "--now", timer(name))
    for kind in ("service", "timer"):
        path(name, kind).unlink(missing_ok=True)
    systemctl("daemon-reload")
    return True

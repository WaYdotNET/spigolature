"""The jobs that the config asks for, and how to run a command of the system."""

import datetime as dt
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

from spigolature import config
from spigolature.config import Config

DAILY, INTERVAL = NAMES = ("daily", "interval")


@dataclass(frozen=True)
class Job:
    """A command that the system starts at a time of the day, or at an interval in seconds."""

    name: str
    command: tuple[str, ...]
    at: dt.time | None = None
    every: int | None = None


def program(path: Path, *args: str) -> tuple[str, ...]:
    """Return the command that runs this program with a config file."""
    own = () if path == config.DEFAULT_PATH else ("--config", str(path.resolve()))
    return (sys.executable, "-m", "spigolature", *args, *own)


def wanted(settings: Config, path: Path) -> dict[str, Job | None]:
    """Return each job, or None for a job that is off."""
    refresh = settings.refresh
    daily = Job(DAILY, program(path, "run", "--by", DAILY), at=refresh.daily)
    interval = Job(INTERVAL, program(path, "run", "--live", "--by", INTERVAL), every=refresh.interval)
    return {DAILY: daily if refresh.daily else None, INTERVAL: interval if refresh.interval else None}


def system(*command: str) -> bool:
    """Run a command of the system, and tell if it worked."""
    try:
        return subprocess.run(command, capture_output=True, timeout=60).returncode == 0
    except OSError, subprocess.TimeoutExpired:
        return False

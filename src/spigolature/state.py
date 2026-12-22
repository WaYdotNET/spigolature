"""The files that are not in the vault: the live data, the lock and the log of the runs."""

import contextlib
import datetime as dt
import fcntl
import os
import sys
import time
from collections.abc import Iterator
from pathlib import Path
from typing import IO

LOG_LINES = 200


def folder() -> Path:
    """Return the cache folder of the system for this program."""
    if sys.platform == "darwin":
        return Path.home() / "Library/Caches/spigolature"
    return Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "spigolature"


def live_path() -> Path:
    """Return the file of the live data."""
    return folder() / "live.json"


def log_path() -> Path:
    """Return the log of the runs."""
    return folder() / "runs.log"


def age() -> float:
    """Return the seconds from the last live run, also of one that found no network."""
    path = folder() / "last-run"
    return time.time() - path.stat().st_mtime if path.exists() else float("inf")


def mark_run() -> None:
    """Remember that a live run started now."""
    folder().mkdir(parents=True, exist_ok=True)
    (folder() / "last-run").touch()


def take(file: IO, wait: bool) -> bool:
    """Lock a file, and tell if it worked."""
    try:
        fcntl.flock(file, fcntl.LOCK_EX | (0 if wait else fcntl.LOCK_NB))
    except BlockingIOError:
        return False
    return True


@contextlib.contextmanager
def only_one(wait: bool) -> Iterator[bool]:
    """Take the lock of the runs. Without `wait`, give False when another run has it."""
    folder().mkdir(parents=True, exist_ok=True)
    with (folder() / "lock").open("w") as file:
        yield take(file, wait)


def log(started_by: str, text: str, now: dt.datetime) -> None:
    """Add one line to the log, and keep only the last ones."""
    folder().mkdir(parents=True, exist_ok=True)
    path = log_path()
    lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
    lines.append(f"{now:%Y-%m-%d %H:%M:%S} {started_by}: {text}")
    path.write_text("\n".join(lines[-LOG_LINES:]) + "\n", encoding="utf-8")

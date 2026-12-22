"""One JSON file for each day, in the vault."""

import datetime as dt
import json
from pathlib import Path

from spigolature.days import Commit, Day
from spigolature.errors import UserError
from spigolature.files import write_changed

VERSION = 1


def day_path(folder: Path, day: dt.date) -> Path:
    """Return the data file of a day."""
    return folder / "data" / f"{day:%Y}" / f"{day.isoformat()}.json"


def commit_record(commit: Commit) -> dict:
    """Return a commit as JSON values."""
    return {"repo": commit.repo, "time": commit.time.isoformat(), "sha": commit.sha, "subject": commit.subject}


def read_commit(record: dict) -> Commit:
    """Return a commit from its JSON values."""
    return Commit(record["repo"], dt.datetime.fromisoformat(record["time"]), record["sha"], record["subject"])


def read_day(path: Path, day: dt.date) -> Day:
    """Read a data file. Another version can have other keys, so the version comes first."""
    record = json.loads(path.read_text(encoding="utf-8"))
    if record["version"] != VERSION:
        raise UserError("data_too_new", path=path)
    return Day(day, tuple(map(read_commit, record["commits"])))


def load(folder: Path, day: dt.date) -> Day:
    """Read a day. A day with no file is empty."""
    path = day_path(folder, day)
    try:
        return read_day(path, day) if path.exists() else Day(day)
    except (ValueError, KeyError, TypeError):
        raise UserError("data_not_valid", path=path) from None


def save(folder: Path, day: Day) -> bool:
    """Write a day when it changed, and tell if it did."""
    record = {"version": VERSION, "date": day.date.isoformat(), "commits": list(map(commit_record, day.commits))}
    return write_changed(day_path(folder, day.date), json.dumps(record, ensure_ascii=False, indent=1) + "\n")

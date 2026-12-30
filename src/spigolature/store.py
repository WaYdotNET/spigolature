"""One JSON file for each day, in the vault."""

import datetime as dt
import json
from pathlib import Path

from spigolature.days import Card, Commit, Day, Document, Request, Session, Usage
from spigolature.errors import UserError
from spigolature.files import write_changed

VERSION = 2
KINDS = {
    "commits": Commit,
    "requests": Request,
    "cards": Card,
    "sessions": Session,
    "usage": Usage,
    "documents": Document,
}
TIMES = ("time", "opened", "merged", "updated", "started", "since", "ready", "first_review")
LISTS = ("did", "red")


def day_path(folder: Path, day: dt.date) -> Path:
    """Return the data file of a day."""
    return folder / "data" / f"{day:%Y}" / f"{day.isoformat()}.json"


def as_json(value: object) -> object:
    """Return a value of a record as JSON."""
    return value.isoformat() if isinstance(value, dt.datetime) else value


def read_record(kind: type, record: dict) -> object:
    """Return a record from its JSON values."""
    times = {name: dt.datetime.fromisoformat(record[name]) for name in TIMES if record.get(name)}
    lists = {name: tuple(record[name]) for name in LISTS if name in record}
    return kind(**{**record, **times, **lists})


def day_record(day: Day) -> dict:
    """Return a day as JSON values."""
    records = {
        name: [{key: as_json(value) for key, value in vars(item).items()} for item in getattr(day, name)]
        for name in KINDS
    }
    return {"version": VERSION, "date": day.date.isoformat(), "done": day.done, "failed": day.failed, **records}


def read_day(path: Path, day: dt.date) -> Day:
    """Read a data file. A newer version can have other keys, so the version comes first."""
    data = json.loads(path.read_text(encoding="utf-8"))
    if data["version"] > VERSION:
        raise UserError("data_too_new", path=path)
    records = {name: tuple(read_record(kind, item) for item in data.get(name, ())) for name, kind in KINDS.items()}
    return Day(day, **records, done=tuple(data["done"]), failed=tuple(data["failed"]))


def load(folder: Path, day: dt.date) -> Day:
    """Read a day. A day with no file is empty."""
    path = day_path(folder, day)
    try:
        return read_day(path, day) if path.exists() else Day(day)
    except ValueError, KeyError, TypeError:
        raise UserError("data_not_valid", path=path) from None


def dates(folder: Path) -> list[dt.date]:
    """Return the days that have a file, the oldest first."""
    return sorted(dt.date.fromisoformat(path.stem) for path in folder.glob("data/????/????-??-??.json"))


def load_all(folder: Path) -> dict[dt.date, Day]:
    """Read every day that has a file, the oldest first."""
    return {date: load(folder, date) for date in dates(folder)}


def save(folder: Path, day: Day) -> bool:
    """Write a day when it changed, and tell if it did."""
    text = json.dumps(day_record(day), ensure_ascii=False, indent=1)
    return write_changed(day_path(folder, day.date), text + "\n")

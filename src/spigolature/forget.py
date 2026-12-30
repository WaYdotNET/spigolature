"""Delete the data of one source."""

import datetime as dt
from collections.abc import Callable
from dataclasses import replace

from spigolature import scan, store
from spigolature.config import AGENTS, Config
from spigolature.days import Day

# Two sources can give the same kind of record. The address tells which one it was.
GITLAB_URL, LINEAR_URL = "/-/merge_requests/", "linear.app/"


def of_agent(name: str) -> dict[str, Callable]:
    """Return the records of an agent."""
    return {"sessions": lambda item: item.tool == name, "usage": lambda item: item.tool == name}


RECORDS: dict[str, dict[str, Callable]] = {
    "git": {"commits": lambda item: True},
    "github": {"requests": lambda item: GITLAB_URL not in item.url},
    "gitlab": {"requests": lambda item: GITLAB_URL in item.url},
    "jira": {"cards": lambda item: LINEAR_URL not in item.url},
    "linear": {"cards": lambda item: LINEAR_URL in item.url},
    "documents": {"documents": lambda item: True},
    **{name: of_agent(name) for name in AGENTS},
}


def without_source(day: Day, name: str) -> Day:
    """Return a day without the records of a source."""
    kept = {kind: tuple(item for item in getattr(day, kind) if not ours(item)) for kind, ours in RECORDS[name].items()}
    states = {
        state: tuple(mark for mark in getattr(day, state) if mark.partition(":")[0] != name)
        for state in ("done", "failed")
    }
    return replace(day, **kept, **states)


def forget(config: Config, name: str, now: dt.datetime) -> scan.Report:
    """Delete the data of a source, and write the boards again."""
    folder = scan.data_folder(config)
    changed = sum(store.save(folder, without_source(day, name)) for day in store.load_all(folder).values())
    report = scan.render_all(config, now)
    report.files += changed
    return report

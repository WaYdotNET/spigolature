"""False data for the tests. Each function has fixed defaults, and a test gives only what it needs."""

import datetime as dt
from dataclasses import replace
from pathlib import Path
from zoneinfo import ZoneInfo

from spigolature import config, texts
from spigolature.boards.parts import Context
from spigolature.config import Config, DocumentsConfig, GitConfig, RefreshConfig
from spigolature.days import Commit, Day, Request, Session, Usage
from spigolature.links import Links
from spigolature.sources import Scope
from spigolature.totals import Book

ME = "ada@example.com"
ROME = ZoneInfo("Europe/Rome")
DATE = dt.date(2026, 3, 10)
ITALIAN = texts.load(["it"])


def make_config(root: Path = Path("/works"), vault: Path = Path("/vault"), **changes: object) -> Config:
    """Build a config with git only."""
    values = {
        "vault": vault,
        "languages": ("it",),
        "timezone": ROME,
        "git": GitConfig((root,), (ME,), ()),
        "github": False,
        "bots_count_as_review": False,
        "approval_checks": (),
        "gitlab": False,
        "jira": None,
        "linear": None,
        "agents": (),
        "accounts": {},
        "groups": {},
        "opens": "",
        "documents": DocumentsConfig((), "type", "status"),
        "boxes": tuple(config.ESSENTIAL),
        "refresh": RefreshConfig(None, None, (), 600),
        "notes": {},
        "properties": False,
        "review": None,
    }
    return Config(**{**values, **changes})


def make_scope(settings: Config, *dates: str, today: str = "") -> Scope:
    """Build the scope of some days in sequence. The last one is today, unless the test says another day."""
    days = [Day(dt.date.fromisoformat(date)) for date in dates]
    return Scope(settings, days, dt.date.fromisoformat(today or dates[-1]))


def make_commit(repo: str = "team/app", subject: str = "add a page", minute: int = 0, date: dt.date = DATE) -> Commit:
    """Build a commit. Two with a different minute are different commits."""
    time = dt.datetime.combine(date, dt.time(9), dt.UTC) + dt.timedelta(minutes=minute)
    return Commit(repo, time, f"{date}-{repo}-{minute}", subject)


def make_reviewed(number: int, *, wait: float, after: float) -> Request:
    """Build a merged pull request that waited some hours for its first review, and some more for the merge."""
    request = make_request(number, "merged")
    first = request.opened + dt.timedelta(hours=wait)
    return replace(request, ready=request.opened, first_review=first, merged=first + dt.timedelta(hours=after))


def make_request(number: int, *did: str, repo: str = "team/shop", title: str = "add a page", hours: int = 2) -> Request:
    """Build a pull request that merged some hours after its opening."""
    opened = dt.datetime(2026, 3, 10, 9, tzinfo=dt.UTC)
    url = f"https://github.com/{repo}/pull/{number}"
    return Request(repo, number, title, url, opened, opened + dt.timedelta(hours=hours), did)


def make_usage(tool: str = "omp", messages: int = 1, cost: float = 1.0, **changes: object) -> Usage:
    """Build a row of AI usage."""
    names = {"account": "a1", "model": "claude-opus-5", "role": "main", "area": "team", "project": "app"}
    numbers = dict.fromkeys(("input", "output", "cache_read", "cache_write"), 10)
    return Usage(tool=tool, messages=messages, cost=cost, **{**names, **numbers, **changes})


def make_session(title: str = "write the page", project: str = "app", number: int = 1) -> Session:
    """Build a session with an agent."""
    return Session("omp", f"s{number}", project, title)


def make_context(*days: Day, today: dt.date = DATE, vault: Path = Path("/vault"), **changes: dict) -> Context:
    """Build what a board needs from some days."""
    book = Book({day.date: day for day in days}, today)
    links = Links(vault, changes.get("notes", {}), ITALIAN)
    return Context(book, ITALIAN, links, {"a1": "Work"}, groups=changes.get("groups", {}))

"""What is open now: the change requests and the cards. The last good answers are in the cache."""

import datetime as dt
import json
from collections.abc import Callable, Iterable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, replace
from pathlib import Path

from spigolature.config import Config
from spigolature.errors import SourceError
from spigolature.files import write_changed
from spigolature.sources import Source
from spigolature.store import as_json, read_record

STALE_DAYS = 30
READY, BROKEN, ASK, WAITING, DRAFT, STALE = STEPS = ("ready", "broken", "ask", "waiting", "draft", "stale")
# Each reason that stops a merge has a text in the language files.
CONFLICT, CHANGES, CHECKS = "conflict", "changes", "checks"
# How a session with an agent ended, the one that needs the user more first. Each one has a text too.
QUESTION, STOPPED, NO_ANSWER, FINISHED = ENDINGS = ("question", "stopped", "no_answer", "finished")
# A session that works now has no text, because the home does not show it.
WORKING = "working"
SESSION_TIME = dt.timedelta(days=3)
# The end of a turn can be the end of the work, so it waits less.
LONGEST = {FINISHED: dt.timedelta(days=1)}
# An agent can still work on a message that is newer than this.
SHORTEST = {NO_ANSWER: dt.timedelta(minutes=10)}


def stale_limit(now: dt.datetime) -> dt.datetime:
    """Return the last moment of a change that is too old: more than 30 full days.

    In UTC each day has 24 hours, also when the clock changes.
    """
    return now.astimezone(dt.UTC) - dt.timedelta(days=STALE_DAYS + 1)


@dataclass(frozen=True)
class OpenRequest:
    """One open change request. `for_team` is a review that a team must do, and not the user.

    `nobody_asked` is an own request with no reviewer and no review. `since` is when the wait of its step started, or
    None when the source does not tell it. `red` has the names of the red checks, when the source gives them.
    `conflict_unknown` is true when the source does not know yet if there is a conflict.
    """

    repo: str
    number: int
    title: str
    url: str
    author: str
    opened: dt.datetime
    updated: dt.datetime
    draft: bool = False
    approved: bool = False
    problem: str = ""
    checks_run: bool = False
    for_team: bool = False
    since: dt.datetime | None = None
    nobody_asked: bool = False
    red: tuple[str, ...] = ()
    conflict_unknown: bool = False

    def step(self, now: dt.datetime) -> str:
        """Return what the request needs to go on."""
        if self.draft:
            return DRAFT
        if self.can_merge:
            return READY
        if self.updated <= stale_limit(now):
            return STALE
        return BROKEN if self.problem else self.review_step

    @property
    def review_step(self) -> str:
        """Return who must act on a request that nothing stops: the user, when it has no reviewer, or others."""
        return ASK if self.nobody_asked and not self.approved else WAITING

    @property
    def can_merge(self) -> bool:
        """Tell if somebody approved the request and nothing stops it."""
        return self.approved and not self.problem and not self.checks_run


@dataclass(frozen=True)
class OpenCard:
    """One card in progress. `started` is when the work on it started, or None when the source does not tell it."""

    key: str
    title: str
    status: str
    url: str
    person: str
    updated: dt.datetime
    started: dt.datetime | None = None


@dataclass(frozen=True)
class OpenSession:
    """The last state of a session with a coding agent. There is no text of the conversation, only its title."""

    tool: str
    id: str
    project: str
    title: str
    ending: str
    updated: dt.datetime

    @property
    def name(self) -> tuple[str, str]:
        """Return what the user knows of the session. Without a title, two sessions are never the same."""
        return self.project, self.title or self.id

    def age(self, now: dt.datetime) -> dt.timedelta:
        """Return the time from the last message. It can come after the start of the scan, and then it is zero."""
        return max(now - self.updated, dt.timedelta())

    def waits(self, now: dt.datetime) -> bool:
        """Tell if the session waits for the user."""
        if self.ending == WORKING:
            return False
        shortest, longest = SHORTEST.get(self.ending, dt.timedelta()), LONGEST.get(self.ending, SESSION_TIME)
        return shortest <= self.age(now) <= longest


KINDS = {"open": OpenRequest, "reviews": OpenRequest, "cards": OpenCard, "team": OpenCard, "sessions": OpenSession}


@dataclass(frozen=True)
class Part:
    """The last good answer of a source for one box."""

    at: dt.datetime
    records: list
    failed: bool = False


type Live = dict[tuple[str, str], Part]


def load(path: Path) -> Live:
    """Read the cache. A cache that this version cannot read is empty."""
    try:
        saved = json.loads(path.read_text(encoding="utf-8"))
        return {
            (part["source"], part["box"]): Part(
                dt.datetime.fromisoformat(part["at"]),
                [read_record(KINDS[part["box"]], record) for record in part["records"]],
                part["failed"],
            )
            for part in saved
        }
    except OSError, ValueError, KeyError, TypeError:
        return {}


def save(path: Path, live: Live) -> None:
    """Write the cache."""
    parts = [
        {
            "source": source,
            "box": box,
            "at": part.at.isoformat(),
            "failed": part.failed,
            "records": [{key: as_json(value) for key, value in vars(record).items()} for record in part.records],
        }
        for (source, box), part in live.items()
    ]
    write_changed(path, json.dumps(parts, ensure_ascii=False))


def ask(read: Callable[[Config], list], config: Config) -> list | SourceError:
    """Return the records, or the error of a source that did not answer."""
    try:
        return read(config)
    except SourceError as error:
        return error


def ask_all(sources: Iterable[Source], config: Config) -> dict[tuple[str, str], list | SourceError]:
    """Ask the sources for the boxes of the home, all of them at the same time."""
    wanted = {(source.name, box): source.live[box] for source in sources for box in source.live if needs(box, config)}
    with ThreadPoolExecutor() as pool:
        answers = pool.map(lambda read: ask(read, config), wanted.values())
        return dict(zip(wanted, answers, strict=True))


def with_conflicts(old: list[OpenRequest], new: list[OpenRequest]) -> list[OpenRequest]:
    """Keep the conflicts of the last answer that the source does not know now.

    After each change of the main branch, GitHub forgets the conflicts, and it finds them again some minutes later.
    """
    known = {request.url for request in old if request.problem == CONFLICT}
    return [
        replace(request, problem=CONFLICT, since=None) if request.conflict_unknown and request.url in known else request
        for request in new
    ]


def next_part(last: Part, box: str, records: list, now: dt.datetime) -> Part:
    """Return the new answer of a source for a box."""
    return Part(now, with_conflicts(last.records, records) if box == "open" else records)


def refresh(old: Live, answers: dict[tuple[str, str], list | SourceError], now: dt.datetime) -> Live:
    """Take the new answers. A source that failed keeps its last good one."""
    new = {}
    for key, answer in answers.items():
        last = old.get(key, Part(now, []))
        failed = isinstance(answer, SourceError)
        new[key] = replace(last, failed=True) if failed else next_part(last, key[1], answer, now)
    return new


def needs(box: str, config: Config) -> bool:
    """Tell if the home shows a kind of live data. A box that is off gets no request."""
    return {"open": "changes"}.get(box, box) in config.boxes

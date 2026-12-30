"""The work of one day: its records, and how a new scan adds to them."""

import datetime as dt
import re
from collections import Counter
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, replace
from operator import attrgetter

SQUASH_SUFFIX = re.compile(r" \(#\d+\)$")
CARD_KEY = re.compile(r"\b([A-Z][A-Z0-9]{1,9})-[1-9]\d*\b")
# These look like the key of a card, but they are names of standards.
NOT_CARDS = frozenset({"AES", "CVE", "CWE", "GHSA", "HTTP", "ISO", "PR", "RFC", "SHA", "TLS", "UTF"})
ESTIMATE = "estimate"


@dataclass(frozen=True)
class Commit:
    """One commit of the user. `repo` is the path of the repository from its root folder.

    A commit from an old history can have no time and no sha.
    """

    repo: str
    time: dt.datetime | None
    sha: str
    subject: str

    @property
    def moment(self) -> tuple[float, str]:
        """An amend and a rebase change the sha, but they keep the author time."""
        return self.time.timestamp() if self.time else 0.0, self.repo

    @property
    def copy_key(self) -> tuple[float, str, str]:
        """The time alone is not enough: an agent can make two commits in the same second."""
        return *self.moment, self.subject


@dataclass(frozen=True)
class Request:
    """One change request: a pull request, or a merge request. `did` is what the user did with it on the day.

    `ready` and `first_review` are the two ends of the wait for a review. Only an own request with a review has them.
    """

    repo: str
    number: int
    title: str
    url: str
    opened: dt.datetime | None
    merged: dt.datetime | None
    did: tuple[str, ...]
    ready: dt.datetime | None = None
    first_review: dt.datetime | None = None

    @property
    def key(self) -> tuple[str, int]:
        """The number is unique in a repository."""
        return self.repo, self.number


@dataclass(frozen=True)
class Card:
    """One card of the user. A card that only a text names has no title, status or address."""

    key: str
    title: str = ""
    status: str = ""
    url: str = ""


@dataclass(frozen=True)
class Session:
    """One session with a coding agent. There is no text of the conversation, only its title."""

    tool: str
    id: str
    project: str
    title: str

    @property
    def key(self) -> tuple[str, str]:
        """Each tool gives an id to its sessions."""
        return self.tool, self.id


@dataclass(frozen=True)
class Usage:
    """The answers of one model, for one account and one project. The cost is the list price in dollars."""

    tool: str
    account: str
    model: str
    role: str
    area: str
    project: str
    messages: int
    input: int
    output: int
    cache_read: int
    cache_write: int
    cost: float

    @property
    def tokens(self) -> int:
        """Return all the tokens. Most of them are the ones that the cache gives again."""
        return self.input + self.output + self.cache_read + self.cache_write


@dataclass(frozen=True)
class Document:
    """One document of the vault, with the path that a link uses."""

    path: str
    type: str
    status: str


@dataclass(frozen=True)
class Day:
    """Everything that the scans know about a day.

    `done` has the marks of the sources that answered after the end of the day, so nothing can be missing. `failed` has
    the sources that did not answer to the last scan, and that are not done.
    """

    date: dt.date
    commits: tuple[Commit, ...] = ()
    requests: tuple[Request, ...] = ()
    cards: tuple[Card, ...] = ()
    sessions: tuple[Session, ...] = ()
    usage: tuple[Usage, ...] = ()
    documents: tuple[Document, ...] = ()
    done: tuple[str, ...] = ()
    failed: tuple[str, ...] = ()


# ---------------------------------------------------------------- merge


def first_of(records: Iterable, same: Callable) -> list:
    """Keep the first record of each value of `same`."""
    found: dict = {}
    for record in records:
        found.setdefault(same(record), record)
    return list(found.values())


def without_repeats(commits: Iterable[Commit]) -> list[Commit]:
    """Keep the first commit of each sha, because clones share history, and then one copy of a rebased commit."""
    return first_of(first_of(commits, lambda commit: commit.sha or commit), attrgetter("copy_key"))


def not_rewritten(saved: Sequence[Commit], scanned: Sequence[Commit]) -> list[Commit]:
    """Return the saved commits without the replaced ones: their sha is gone, and a new sha has their moment."""
    known = {commit.sha for commit in saved}
    present = {commit.sha for commit in scanned}
    new_moments = {commit.moment for commit in scanned if commit.sha not in known}
    return [commit for commit in saved if commit.sha in present or commit.moment not in new_moments]


def not_imported(saved: Sequence[Commit], scanned: Sequence[Commit]) -> list[Commit]:
    """Return the saved commits without the ones with no sha that the scan found in git."""
    found = {(commit.repo, plain_subject(commit.subject)) for commit in scanned}
    return [commit for commit in saved if commit.sha or (commit.repo, plain_subject(commit.subject)) not in found]


def merge_commits(saved: Sequence[Commit], scanned: Sequence[Commit]) -> tuple[Commit, ...]:
    """Add the new commits. A saved commit goes away only when its new version takes its place."""
    places = {commit.sha: commit.repo for commit in saved}
    new = [commit for commit in scanned if places.get(commit.sha, commit.repo) == commit.repo]
    old = not_imported(not_rewritten(saved, scanned), scanned)
    return tuple(sorted(without_repeats([*new, *old]), key=attrgetter("copy_key")))


def merge_request(old: Request, new: Request) -> Request:
    """Return the new data of a request with the old actions. An old day file has no times of the review."""
    source = new if new.first_review else old
    did = tuple(sorted({*old.did, *new.did}))
    return replace(new, did=did, ready=source.ready, first_review=source.first_review)


def merge_requests(saved: Sequence[Request], scanned: Sequence[Request]) -> tuple[Request, ...]:
    """Add the new requests. The new answer has the current title, and the saved actions stay."""
    requests = {request.key: request for request in saved}
    for new in scanned:
        requests[new.key] = merge_request(requests.get(new.key, new), new)
    return tuple(requests[key] for key in sorted(requests))


def merge_by_key(saved: Sequence, scanned: Sequence) -> tuple:
    """Add the new records. A new one takes the place of the saved one with the same key."""
    records = {record.key: record for record in (*saved, *scanned)}
    return tuple(records[key] for key in sorted(records))


def tool_messages(usage: Iterable[Usage]) -> Counter[str]:
    """Count the messages of each tool."""
    counts: Counter[str] = Counter()
    for item in usage:
        counts[item.tool] += item.messages
    return counts


def merge_usage(saved: Sequence[Usage], scanned: Sequence[Usage]) -> tuple[Usage, ...]:
    """Take the new usage of a tool when it has all the messages of the saved one.

    A tool deletes its old sessions, and then a scan finds fewer messages. No session has the data of an estimate.
    """
    before, after = tool_messages(saved), tool_messages(scanned)
    newer = {tool for tool, count in after.items() if count >= before[tool]}
    old = [item for item in saved if item.tool not in newer or item.role == ESTIMATE]
    new = [item for item in scanned if item.tool in newer]
    return tuple(sorted((*old, *new), key=lambda item: tuple(vars(item).values())[:6]))


def newest(_saved: Sequence[Document], scanned: Sequence[Document]) -> tuple[Document, ...]:
    """Take the new documents, because the vault itself is the source."""
    return tuple(sorted(scanned, key=attrgetter("path")))


MERGERS = {
    "commits": merge_commits,
    "requests": merge_requests,
    "cards": merge_by_key,
    "sessions": merge_by_key,
    "usage": merge_usage,
    "documents": newest,
}


def add_records(day: Day, kind: str, scanned: Sequence) -> Day:
    """Add the records of a scan to a day. Nothing that is saved goes away."""
    return replace(day, **{kind: MERGERS[kind](getattr(day, kind), scanned)})


# ---------------------------------------------------------------- reading


def plain_subject(subject: str) -> str:
    """Return a subject without the number that a squash adds."""
    return SQUASH_SUFFIX.sub("", subject)


def works(day: Day) -> dict[str, Counter[str]]:
    """Count the commits of each repository by subject. A squash and its commit are one work."""
    repos: dict[str, Counter[str]] = {}
    for commit in day.commits:
        repos.setdefault(commit.repo, Counter())[plain_subject(commit.subject)] += 1
    return repos


def keys_in(texts: Iterable[str]) -> set[str]:
    """Return the keys of the cards in some texts."""
    found = (match for text in texts for match in CARD_KEY.finditer(text))
    return {match[0] for match in found if match[1] not in NOT_CARDS}


def titles_of(day: Day) -> list[str]:
    """Return the texts of a day that can name a card."""
    return [record.title for record in (*day.requests, *day.sessions)] + [commit.subject for commit in day.commits]


def named_keys(day: Day) -> set[str]:
    """Return the keys of the cards in the texts of a day."""
    return keys_in(titles_of(day))


def all_cards(day: Day) -> list[Card]:
    """Return the cards of a day, and the ones that only a text names."""
    known = {card.key for card in day.cards}
    return [*day.cards, *(Card(key) for key in sorted(named_keys(day) - known))]


def all_sessions(day: Day) -> list[Session]:
    """Return the sessions of a day. Two with the same project and title are parts of one work."""
    return first_of(day.sessions, lambda session: (session.project, session.title))

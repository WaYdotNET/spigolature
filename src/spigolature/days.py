"""The work of one day, and how a new scan adds to it."""

import datetime as dt
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from operator import attrgetter


@dataclass(frozen=True)
class Commit:
    """One commit of the user. `repo` is the path of the repository from its root folder."""

    repo: str
    time: dt.datetime
    sha: str
    subject: str

    @property
    def key(self) -> tuple[str, float]:
        """An amend and a rebase change the sha, but they keep the author time."""
        return self.repo, self.time.timestamp()


@dataclass(frozen=True)
class Day:
    """Everything that a scan knows about a day."""

    date: dt.date
    commits: tuple[Commit, ...] = ()


def first_of(commits: Iterable[Commit], same: Callable[[Commit], object]) -> list[Commit]:
    """Keep the first commit of each value of `same`."""
    found: dict[object, Commit] = {}
    for commit in commits:
        found.setdefault(same(commit), commit)
    return list(found.values())


def without_repeats(commits: Iterable[Commit]) -> list[Commit]:
    """Keep the first commit of each sha, because clones share history, and then of each key."""
    return first_of(first_of(commits, attrgetter("sha")), attrgetter("key"))


def merge(saved: Day, scanned: Day) -> Day:
    """Add a new scan to a saved day. Nothing that is saved goes away."""
    places = {commit.sha: commit.repo for commit in saved.commits}
    new = [commit for commit in scanned.commits if places.get(commit.sha, commit.repo) == commit.repo]
    commits = without_repeats([*new, *saved.commits])
    return Day(saved.date, tuple(sorted(commits, key=lambda commit: commit.key[::-1])))

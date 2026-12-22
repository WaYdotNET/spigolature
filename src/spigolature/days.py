"""The work of one day, and how a new scan adds to it."""

import datetime as dt
import re
from collections import Counter
from collections.abc import Callable, Iterable
from dataclasses import dataclass, replace
from operator import attrgetter

SQUASH_SUFFIX = re.compile(r" \(#\d+\)$")


@dataclass(frozen=True)
class Commit:
    """One commit of the user. `repo` is the path of the repository from its root folder."""

    repo: str
    time: dt.datetime
    sha: str
    subject: str

    @property
    def moment(self) -> tuple[float, str]:
        """An amend and a rebase change the sha, but they keep the author time."""
        return self.time.timestamp(), self.repo

    @property
    def copy_key(self) -> tuple[float, str, str]:
        """The time alone is not enough: an agent can make two commits in the same second."""
        return *self.moment, self.subject


@dataclass(frozen=True)
class Request:
    """One change request, a pull request on GitHub. `did` is what the user did with it on the day."""

    repo: str
    number: int
    title: str
    url: str
    opened: dt.datetime
    merged: dt.datetime | None
    did: tuple[str, ...]

    @property
    def key(self) -> tuple[str, int]:
        """The number is unique in a repository."""
        return self.repo, self.number


@dataclass(frozen=True)
class Day:
    """Everything that the scans know about a day.

    `done` has the sources that answered after the end of the day, so nothing can be missing. `failed` has the sources
    that did not answer to the last scan, and that are not done.
    """

    date: dt.date
    commits: tuple[Commit, ...] = ()
    requests: tuple[Request, ...] = ()
    done: tuple[str, ...] = ()
    failed: tuple[str, ...] = ()


def first_of(commits: Iterable[Commit], same: Callable[[Commit], object]) -> list[Commit]:
    """Keep the first commit of each value of `same`."""
    found: dict[object, Commit] = {}
    for commit in commits:
        found.setdefault(same(commit), commit)
    return list(found.values())


def without_repeats(commits: Iterable[Commit]) -> list[Commit]:
    """Keep the first commit of each sha, because clones share history, and then one copy of a rebased commit."""
    return first_of(first_of(commits, attrgetter("sha")), attrgetter("copy_key"))


def not_rewritten(saved: Day, scanned: Day) -> list[Commit]:
    """Return the saved commits without the replaced ones: their sha is gone, and a new sha has their moment."""
    known = {commit.sha for commit in saved.commits}
    present = {commit.sha for commit in scanned.commits}
    new_moments = {commit.moment for commit in scanned.commits if commit.sha not in known}
    return [commit for commit in saved.commits if commit.sha in present or commit.moment not in new_moments]


def merge_commits(saved: Day, scanned: Day) -> tuple[Commit, ...]:
    """Add the new commits. A saved commit goes away only when its new version takes its place."""
    places = {commit.sha: commit.repo for commit in saved.commits}
    new = [commit for commit in scanned.commits if places.get(commit.sha, commit.repo) == commit.repo]
    commits = without_repeats([*new, *not_rewritten(saved, scanned)])
    return tuple(sorted(commits, key=attrgetter("copy_key")))


def merge_requests(saved: Day, scanned: Day) -> tuple[Request, ...]:
    """Add the new requests. The new answer has the current title, and the saved actions stay."""
    requests = {request.key: request for request in saved.requests}
    for new in scanned.requests:
        old = requests.get(new.key, new)
        requests[new.key] = replace(new, did=tuple(sorted({*old.did, *new.did})))
    return tuple(requests[key] for key in sorted(requests))


def merge(saved: Day, scanned: Day) -> Day:
    """Add a new scan to a saved day. Nothing that is saved goes away."""
    done = {*saved.done, *scanned.done}
    return Day(
        saved.date,
        commits=merge_commits(saved, scanned),
        requests=merge_requests(saved, scanned),
        done=tuple(sorted(done)),
        failed=tuple(sorted({*scanned.failed} - done)),
    )


def works(day: Day) -> dict[str, Counter[str]]:
    """Count the commits of each repository by subject. A squash repeats a commit and adds the number of its request."""
    repos: dict[str, Counter[str]] = {}
    for commit in day.commits:
        repos.setdefault(commit.repo, Counter())[SQUASH_SUFFIX.sub("", commit.subject)] += 1
    return repos

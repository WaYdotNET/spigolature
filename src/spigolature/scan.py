"""One scan: read the sources, save the days, write the boards."""

import datetime as dt
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path

from spigolature import store, texts
from spigolature.boards import day as day_board
from spigolature.config import Config
from spigolature.days import Commit, Day, Request, merge
from spigolature.errors import SourceError
from spigolature.files import write_changed
from spigolature.sources import git, github

LAST_DAYS = 7
FOLDER = "Spigolature"


@dataclass(frozen=True)
class Report:
    """What a scan did, for the message to the user."""

    days: int
    repos: int
    files: int
    broken_repos: list[Path]
    failures: dict[str, str]


@dataclass
class Found:
    """The answers of the sources. `failures` has the reason of each source that did not answer."""

    commits: list[Commit] = field(default_factory=list)
    requests: list[tuple[dt.date, Request]] = field(default_factory=list)
    answered: list[str] = field(default_factory=list)
    failures: dict[str, str] = field(default_factory=dict)

    def day(self, date: dt.date, today: dt.date) -> Day:
        """Return the part of one day."""
        return Day(
            date,
            commits=tuple(commit for commit in self.commits if commit.time.date() == date),
            requests=tuple(request for day, request in self.requests if day == date),
            done=tuple(self.answered) if date < today else (),
            failed=tuple(self.failures),
        )


def last_days(today: dt.date, number: int = LAST_DAYS) -> list[dt.date]:
    """Return the last days, today included, the oldest first."""
    return [today - dt.timedelta(days=back) for back in reversed(range(number))]


def add_requests(found: Found, since: dt.datetime, config: Config) -> None:
    """Read GitHub when it is on."""
    if not config.github:
        return
    try:
        found.requests = github.collect(since, config.timezone)
    except SourceError as error:
        found.failures[github.NAME] = str(error)
    else:
        found.answered.append(github.NAME)


def write(folder: Path, days: Sequence[Day], words: texts.Texts) -> int:
    """Write the data and the board of each day, and count the files that changed."""
    data = [store.save(folder, day) for day in days]
    boards = [write_changed(day_board.path(folder, day.date), day_board.render(day, words)) for day in days]
    return sum(data + boards)


def run(config: Config, today: dt.date) -> Report:
    """Scan the last days. The saved days load first, so a data file with a problem stops the scan before it writes."""
    folder = config.vault / FOLDER
    saved = [store.load(folder, date) for date in last_days(today)]
    since = dt.datetime.combine(saved[0].date, dt.time(), config.timezone)
    git_scan = git.collect(config.git, since, config.timezone)
    found = Found(git_scan.commits)
    add_requests(found, since, config)
    days = [merge(day, found.day(day.date, today)) for day in saved]
    files = write(folder, days, texts.load(config.languages))
    return Report(len(days), git_scan.repos, files, git_scan.failed, found.failures)

"""One scan: read the sources, save the days, write the boards."""

import datetime as dt
from dataclasses import dataclass
from pathlib import Path

from spigolature import store, texts
from spigolature.boards import day as day_board
from spigolature.config import Config
from spigolature.days import Day, merge
from spigolature.files import write_changed
from spigolature.sources import git

LAST_DAYS = 7
FOLDER = "Spigolature"


@dataclass(frozen=True)
class Report:
    """What a scan did, for the message to the user."""

    days: int
    repos: int
    files: int
    failed: list[Path]


def last_days(today: dt.date, number: int = LAST_DAYS) -> list[dt.date]:
    """Return the last days, today included, the oldest first."""
    return [today - dt.timedelta(days=back) for back in reversed(range(number))]


def write(folder: Path, day: Day, words: texts.Texts) -> int:
    """Write the data and the board of a day, and count the files that changed."""
    board = day_board.path(folder, day.date)
    return store.save(folder, day) + write_changed(board, day_board.render(day, words))


def run(config: Config, today: dt.date) -> Report:
    """Scan the last days. The saved days load first, so a data file with a problem stops the scan before it writes."""
    folder = config.vault / FOLDER
    dates = last_days(today)
    saved = [store.load(folder, date) for date in dates]
    found = git.collect(config.git, dates, config.timezone)
    words = texts.load(config.languages)
    files = sum(write(folder, merge(*pair), words) for pair in zip(saved, found.days, strict=True))
    return Report(len(dates), found.repos, files, found.failed)

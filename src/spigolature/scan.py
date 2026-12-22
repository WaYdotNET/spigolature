"""One scan: ask each source, save the days, write the boards."""

import datetime as dt
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field, replace
from functools import partial
from itertools import groupby
from pathlib import Path

from spigolature import live, periods, state, store, texts
from spigolature.boards import day as day_board
from spigolature.boards import home as home_board
from spigolature.boards import period as period_board
from spigolature.boards.parts import Context
from spigolature.config import Config
from spigolature.days import Day, add_records
from spigolature.errors import SourceError
from spigolature.files import write_changed
from spigolature.links import FOLDER, HOME, Links, board
from spigolature.periods import DAILY, ONE_DAY, Period
from spigolature.sources import Answer, Scope, Source, claude, documents, git, github, jira, omp
from spigolature.totals import Book

LAST_DAYS = 7
# Jira is after the sources with the texts, because it looks for the cards that they name.
SOURCES = (git.SOURCE, github.SOURCE, claude.SOURCE, omp.SOURCE, documents.SOURCE, jira.SOURCE)

type Warning = tuple[str, dict]


@dataclass
class Report:
    """What a scan did, for the message to the user."""

    days: int = 0
    files: int = 0
    warnings: list[Warning] = field(default_factory=list)

    def __add__(self, other: Report) -> Report:
        """Add the report of another scan."""
        return Report(self.days + other.days, self.files + other.files, unique(self.warnings + other.warnings))


def unique(warnings: Iterable[Warning]) -> list[Warning]:
    """Return each warning one time."""
    return list({repr(warning): warning for warning in warnings}.values())


def days_until(first: dt.date, last: dt.date) -> list[dt.date]:
    """Return the days from the first to the last."""
    return [first + ONE_DAY * number for number in range((last - first).days + 1)]


def recent_days(today: dt.date) -> list[dt.date]:
    """Return the last days, today included."""
    return days_until(today - ONE_DAY * (LAST_DAYS - 1), today)


def data_folder(config: Config) -> Path:
    """Return the folder of the package in the vault."""
    return config.vault / FOLDER


def active(config: Config) -> list[Source]:
    """Return the sources that are on."""
    return [source for source in SOURCES if source.is_on(config)]


# ---------------------------------------------------------------- days


def with_answer(day: Day, source: Source, answer: Answer, today: dt.date) -> Day:
    """Add an answer to a day, and mark the source as done when the day is over."""
    for kind, records in answer.records.items():
        day = add_records(day, kind, [record for date, record in records if date == day.date])
    done = {*day.done, source.name} if day.date < today else {*day.done}
    return replace(day, done=tuple(sorted(done)), failed=tuple(name for name in day.failed if name != source.name))


def with_failure(day: Day, source: Source) -> Day:
    """Mark a source that did not answer. The saved data stays."""
    return replace(day, failed=tuple(sorted({*day.failed, source.name})))


def pending(source: Source, days: Iterable[Day]) -> list[Day]:
    """Return the days that a source must read. A day that is done gets no request."""
    return [day for day in days if source.always or source.name not in day.done]


def failure(source: str, error: SourceError) -> Warning:
    """Return the warning about a source that did not answer."""
    return "source_failed", {"source": source, "reason": str(error)}


def ask(source: Source, days: dict[dt.date, Day], config: Config, today: dt.date) -> list[Warning]:
    """Ask a source for the days that it must read, change them, and return the warnings."""
    wanted = pending(source, days.values())
    if not wanted:
        return []
    try:
        answer = source.collect(Scope(config, wanted, today))
    except SourceError as error:
        days.update({day.date: with_failure(day, source) for day in wanted})
        return [failure(source.name, error)]
    days.update({day.date: with_answer(day, source, answer, today) for day in wanted})
    return answer.warnings


def without_old_failures(day: Day, sources: Iterable[Source]) -> Day:
    """Remove the failures of the sources that are off now."""
    names = {source.name for source in sources}
    return replace(day, failed=tuple(name for name in day.failed if name in names))


def scan_days(config: Config, dates: Sequence[dt.date], sources: list[Source], today: dt.date) -> Report:
    """Read some days and save them. They load first, so a file with a problem stops the scan before it writes."""
    folder, on = data_folder(config), active(config)
    days = {date: without_old_failures(store.load(folder, date), on) for date in dates}
    report = Report(len(days))
    for source in sources:
        report.warnings += ask(source, days, config, today)
    report.files = sum(store.save(folder, day) for day in days.values())
    return report


# ---------------------------------------------------------------- boards


def make_context(config: Config, today: dt.date) -> Context:
    """Read every day of the vault, for the boards."""
    words = texts.load(config.languages)
    book = Book(store.load_all(data_folder(config)), today)
    return Context(book, words, Links(config.vault, config.notes, words), config.accounts)


def periods_from(book: Book, since: dt.date) -> list[Period]:
    """Return the periods that can change with the data of a day: its own, the later ones, and the ones just before.

    A board compares its numbers with the periods before it, and links the periods near it.
    """
    dates = [date for date in book.days if date >= since]
    found = [periods.of_day(kind, date) for kind in periods.KINDS for date in dates]
    first = [periods.of_day(kind, since) for kind in periods.KINDS]
    near = [book.near(period, -1) for period in first]
    return list(dict.fromkeys(period for period in (*near, *found) if period))


def write_board(config: Config, period: Period, context: Context) -> bool:
    """Write the board of a period when it changed."""
    render = day_board.render if period.kind == DAILY else period_board.render
    return write_changed(config.vault / f"{board(period)}.md", render(period, context))


def write_boards(config: Config, context: Context, since: dt.date) -> int:
    """Write the boards from a day, and count the files that changed."""
    return sum(write_board(config, period, context) for period in periods_from(context.book, since))


def write_home(config: Config, context: Context, now: dt.datetime) -> int:
    """Write the home from the last live data."""
    home = home_board.Home(context, live.load(state.live_path()), now)
    return write_changed(config.vault / f"{HOME}.md", home_board.render(config.boxes, home))


def write_from(config: Config, since: dt.date, now: dt.datetime) -> int:
    """Write the boards from a day, and the home."""
    context = make_context(config, now.date())
    return write_boards(config, context, since) + write_home(config, context, now)


# ---------------------------------------------------------------- commands


def refresh_live(config: Config, now: dt.datetime) -> list[Warning]:
    """Ask again what is open now."""
    path = state.live_path()
    answers = live.ask_all(active(config), config)
    live.save(path, live.refresh(live.load(path), answers, now))
    return [failure(source, error) for (source, _), error in answers.items() if isinstance(error, SourceError)]


def sources_for(config: Config, fast: bool) -> list[Source]:
    """Return the sources of a run. A fast run leaves out the slow ones of this computer."""
    return [source for source in active(config) if not (fast and source.slow)]


def run(config: Config, now: dt.datetime, fast: bool = False) -> Report:
    """Scan the last days, ask what is open now, and write what changed."""
    dates = recent_days(now.date())
    state.mark_run()
    report = scan_days(config, dates, sources_for(config, fast), now.date())
    report += Report(warnings=refresh_live(config, now))
    report.files += write_from(config, dates[0], now)
    return report


def backfill(config: Config, since: dt.date, now: dt.datetime, tell: Callable[[Period], None]) -> Report:
    """Scan the past, one month at a time. A month that is complete gets no request, so a stop loses little."""
    report = Report()
    for month, days in groupby(days_until(since, now.date() - ONE_DAY), partial(periods.of_day, periods.MONTHLY)):
        tell(month)
        report += scan_days(config, list(days), active(config), now.date())
    report.files += write_from(config, since, now)
    return report


def render_all(config: Config, now: dt.datetime) -> Report:
    """Write every board again from the data, with no request."""
    days = store.dates(data_folder(config))
    return Report(len(days), write_from(config, min(days, default=now.date()), now))

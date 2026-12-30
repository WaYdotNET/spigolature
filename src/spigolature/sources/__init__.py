"""The sources of data. Each module has a name, a test that tells if it is on, and a function that reads it."""

import datetime as dt
from collections.abc import Callable
from dataclasses import dataclass, field

from spigolature.config import Config
from spigolature.days import Day


@dataclass(frozen=True)
class Scope:
    """What a source must read: the days that are not done for it, the oldest first."""

    config: Config
    days: list[Day]
    today: dt.date

    @property
    def dates(self) -> list[dt.date]:
        """Return the days as dates."""
        return [day.date for day in self.days]

    @property
    def start(self) -> dt.datetime:
        """Return the first moment of the first day."""
        return dt.datetime.combine(self.days[0].date, dt.time(), self.config.timezone)

    @property
    def end(self) -> dt.datetime:
        """Return the first moment after the last day."""
        return dt.datetime.combine(self.days[-1].date + dt.timedelta(days=1), dt.time(), self.config.timezone)

    @property
    def is_past(self) -> bool:
        """Tell if all the days are over."""
        return self.days[-1].date < self.today

    def local(self, time: str) -> dt.datetime:
        """Return a time of a tool in the time zone of the user."""
        return dt.datetime.fromisoformat(time).astimezone(self.config.timezone)


@dataclass
class Answer:
    """What a source found: the records of each kind with their day, and the messages for the user."""

    records: dict[str, list[tuple[dt.date, object]]]
    warnings: list[tuple[str, dict]] = field(default_factory=list)


@dataclass(frozen=True)
class Source:
    """One source.

    `always` reads every day again, because the source is on this computer and is fast. `slow` stays out of a live run.
    `live` has a function for each box of the home that shows what is open now. `version` goes up when the source reads
    more data than before: a day that was complete is not complete now, and the next scan that has it reads it again.
    """

    name: str
    is_on: Callable[[Config], bool]
    collect: Callable[[Scope], Answer]
    always: bool = False
    slow: bool = False
    live: dict[str, Callable[[Config], list]] = field(default_factory=dict)
    version: int = 1

    @property
    def mark(self) -> str:
        """Return what a complete day keeps about the source."""
        return self.name if self.version == 1 else f"{self.name}:{self.version}"

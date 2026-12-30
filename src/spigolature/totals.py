"""The sums of some days. Every number of a period comes from the day files."""

import datetime as dt
import statistics
from collections import Counter
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from functools import cache
from operator import attrgetter

from spigolature import periods
from spigolature.days import Card, Day, Document, Request, Usage, all_cards, all_sessions, merge_requests, works
from spigolature.periods import Period

type CardsOf = Callable[[Day], Iterable[Card]]

REGULAR_DAYS, REGULAR_TIME = 5, dt.timedelta(days=30)


def median_hours(times: Iterable[tuple[dt.datetime, dt.datetime]]) -> float | None:
    """Return the median time between two moments, or None when there are none."""
    hours = [(end - start).total_seconds() / 3600 for start, end in times]
    return statistics.median(hours) if hours else None


@dataclass(frozen=True)
class Totals:
    """The work of a period. A request or a card that is in more than one day counts one time."""

    days: int
    repos: Counter[str]
    requests: tuple[Request, ...]
    cards: tuple[Card, ...]
    sessions: int
    usage: tuple[Usage, ...]
    documents: tuple[Document, ...]
    # The merges of the days that can have a cost. The other ones make the cost of a merge too low.
    merges_with_cost: int = 0

    @property
    def commits(self) -> int:
        """Return the number of commits."""
        return self.repos.total()

    def did(self, action: str) -> list[Request]:
        """Return the requests with an action of the user."""
        return [request for request in self.requests if action in request.did]

    @property
    def cost(self) -> float:
        """Return the list price of the AI usage."""
        return sum(item.cost for item in self.usage)

    @property
    def merge_times(self) -> list[float]:
        """Return the hours from the opening to the merge of each merged request."""
        times = [request.merged - request.opened for request in self.did("merged") if request.merged and request.opened]
        return [time.total_seconds() / 3600 for time in times]

    @property
    def merge_hours(self) -> float | None:
        """Return the median time from the opening to the merge, or None with no merge."""
        return statistics.median(self.merge_times) if self.merge_times else None

    @property
    def slow_merge_hours(self) -> float | None:
        """Return the time that one merge in four goes over, or None with less than two merges."""
        times = self.merge_times
        return statistics.quantiles(times, n=4, method="inclusive")[-1] if len(times) > 1 else None

    @property
    def reviewed_merges(self) -> list[Request]:
        """Return the merged requests that waited for a review."""
        return [request for request in self.did("merged") if request.merged and request.first_review]

    @property
    def review_wait_hours(self) -> float | None:
        """Return the median time that a merged request waited for its first review."""
        return median_hours((request.ready, request.first_review) for request in self.reviewed_merges)

    @property
    def after_review_hours(self) -> float | None:
        """Return the median time from the first review to the merge."""
        return median_hours((request.first_review, request.merged) for request in self.reviewed_merges)

    @property
    def cost_of_merge(self) -> float | None:
        """Return the AI list price for one merged request, or None when one of the two is missing."""
        return self.cost / self.merges_with_cost if self.merges_with_cost and self.cost else None


def has_work(day: Day) -> bool:
    """Tell if a day has some work of the user. A document alone is not work."""
    return bool(day.commits or day.requests or day.cards or day.sessions)


def best_cards(days: Iterable[Day], cards_of: CardsOf = all_cards) -> tuple[Card, ...]:
    """Return each card one time, from the last day that knows its title."""
    cards: dict[str, Card] = {}
    for day in days:
        cards.update({card.key: card for card in cards_of(day) if card.title or card.key not in cards})
    return tuple(cards[key] for key in sorted(cards))


def merges_since(days: Iterable[Day], first: dt.date | None) -> int:
    """Count the merged requests from the first day with a cost."""
    known = (request for day in days if first and day.date >= first for request in day.requests)
    return len({request.key for request in known if "merged" in request.did})


def add(days: list[Day], measured: dt.date | None = None, cards_of: CardsOf = all_cards) -> Totals:
    """Add some days. `measured` is the first day with a cost."""
    repos: Counter[str] = Counter()
    requests: tuple[Request, ...] = ()
    for day in days:
        repos.update({repo: len(subjects) for repo, subjects in works(day).items()})
        requests = merge_requests(requests, day.requests)
    return Totals(
        days=sum(map(has_work, days)),
        repos=repos,
        requests=requests,
        cards=best_cards(days, cards_of),
        sessions=sum(len(all_sessions(day)) for day in days),
        usage=tuple(item for day in days for item in day.usage),
        documents=tuple(document for day in days for document in day.documents),
        merges_with_cost=merges_since(days, measured),
    )


def first_cost(dates: list[dt.date]) -> dt.date | None:
    """Return the day from which the days with a cost are regular, or the first one when they never are.

    A tool deletes its old sessions, so one or two days can stay alone long before the others.
    """
    near = ((date, sum(date <= other < date + REGULAR_TIME for other in dates)) for date in dates)
    return next((date for date, number in near if number >= REGULAR_DAYS), min(dates, default=None))


class Book:
    """Every day that has data, and the sums of its periods."""

    def __init__(self, days: dict[dt.date, Day], today: dt.date, whole: Book | None = None) -> None:
        """Keep the days. `whole` is the book of everything, when these days are the ones of a group.

        The days of a group have all their cards. A text can name also a card of another group.
        """
        self.is_part = whole is not None
        self.cards_of: CardsOf = attrgetter("cards") if whole else all_cards
        self.days = days
        self.today = today
        self.measured = whole.measured if whole else first_cost(sorted(date for date, day in days.items() if day.usage))
        self.worked = sorted(date for date, day in days.items() if has_work(day))
        self.totals = cache(self.add_period)

    def add_period(self, period: Period) -> Totals:
        """Add the days of a period."""
        return add([self.days[date] for date in period.days if date in self.days], self.measured, self.cards_of)

    def until(self, period: Period, last: dt.date) -> Totals:
        """Add the days of a year up to a day of the calendar, to compare two years that are not both complete."""
        end = (last.month, last.day)
        dates = (date for date in period.days if (date.month, date.day) <= end)
        return add([self.days[date] for date in dates if date in self.days], self.measured, self.cards_of)

    def between(self, first: dt.date, last: dt.date) -> Totals:
        """Add the days from the first to the last."""
        return add([day for date, day in self.days.items() if first <= date <= last], self.measured, self.cards_of)

    def is_open(self, period: Period) -> bool:
        """Tell if a period is not complete."""
        return period.last >= self.today

    def has(self, period: Period) -> bool:
        """Tell if a period has work."""
        return any(period.first <= date <= period.last for date in self.worked)

    def near(self, period: Period, step: int) -> Period | None:
        """Return the nearest period with work, before (-1) or after (1)."""
        dates = [date for date in self.worked if (date < period.first if step < 0 else date > period.last)]
        return periods.of_day(period.kind, max(dates) if step < 0 else min(dates)) if dates else None

    def history(self, period: Period, number: int) -> list[Totals]:
        """Return the sums of a period and of the ones before it, the oldest first. A day off is not in the history."""
        found = [period]
        while len(found) < number and (previous := self.previous(found[0])):
            found.insert(0, previous)
        return [self.totals(item) for item in found]

    def previous(self, period: Period) -> Period | None:
        """Return the period before, or None before the first day with work."""
        if period.kind == periods.DAILY:
            return self.near(period, -1)
        found = periods.before(period)
        return found if self.worked and found.last >= self.worked[0] else None

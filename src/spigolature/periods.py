"""The periods that have a board: day, week, month, quarter and year."""

import datetime as dt
from dataclasses import dataclass

DAILY, WEEKLY, MONTHLY, QUARTERLY, YEARLY = KINDS = ("daily", "weekly", "monthly", "quarterly", "yearly")
ONE_DAY = dt.timedelta(days=1)


@dataclass(frozen=True)
class Period:
    """A period with its first and last day. The label is also the name of its file."""

    kind: str
    label: str
    first: dt.date
    last: dt.date

    @property
    def days(self) -> list[dt.date]:
        """Return every day of the period."""
        return [self.first + ONE_DAY * number for number in range((self.last - self.first).days + 1)]


def week_of(day: dt.date) -> Period:
    """Return the ISO week of a day. Its year can be different from the year of the day."""
    year, number, weekday = day.isocalendar()
    monday = day - ONE_DAY * (weekday - 1)
    return Period(WEEKLY, f"{year}-W{number:02}", monday, monday + ONE_DAY * 6)


def months_from(day: dt.date, first: int, number: int) -> tuple[dt.date, dt.date]:
    """Return the first and the last day of some months of the year of a day."""
    after = dt.date(day.year + (first + number > 12), (first + number - 1) % 12 + 1, 1)
    return dt.date(day.year, first, 1), after - ONE_DAY


def quarter_of(day: dt.date) -> Period:
    """Return the quarter of a day."""
    number = (day.month + 2) // 3
    return Period(QUARTERLY, f"{day:%Y}-Q{number}", *months_from(day, 3 * number - 2, 3))


MAKERS = {
    DAILY: lambda day: Period(DAILY, day.isoformat(), day, day),
    WEEKLY: week_of,
    MONTHLY: lambda day: Period(MONTHLY, f"{day:%Y-%m}", *months_from(day, day.month, 1)),
    QUARTERLY: quarter_of,
    YEARLY: lambda day: Period(YEARLY, f"{day:%Y}", *months_from(day, 1, 12)),
}


def of_day(kind: str, day: dt.date) -> Period:
    """Return the period of a kind that has a day."""
    return MAKERS[kind](day)


def before(period: Period) -> Period:
    """Return the period of the same kind that comes before."""
    return of_day(period.kind, period.first - ONE_DAY)


def after(period: Period) -> Period:
    """Return the period of the same kind that comes after."""
    return of_day(period.kind, period.last + ONE_DAY)


CHILDREN = {WEEKLY: DAILY, MONTHLY: WEEKLY, QUARTERLY: MONTHLY, YEARLY: MONTHLY}


def children(period: Period) -> list[Period]:
    """Return the parts of a period: days of a week, weeks of a month, months of a quarter or of a year."""
    kind = CHILDREN[period.kind]
    return list(dict.fromkeys(of_day(kind, day) for day in period.days))

"""The years side by side: the same part of each year, and a column for each quarter."""

import datetime as dt
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, replace
from itertools import batched

from spigolature import groups, periods
from spigolature.boards import html, trends
from spigolature.boards.parts import Context
from spigolature.boards.trends import Trend
from spigolature.days import all_cards
from spigolature.periods import DAILY, QUARTERLY, YEARLY, Period
from spigolature.texts import Texts
from spigolature.totals import Book

YEARS = 4
QUARTERS = 4
# A day with this many cards, and with this part of the cards of its year, is probably one change to many cards.
MANY_CARDS = 50
LARGE_SHARE = 0.1
# A card belongs to a project of the card tool and not to a repository, so only the total has it.
ONLY_IN_TOTAL = "trend_cards"
# These come from the merged requests of a year, so they are as good as the number of those requests.
OF_MERGES = ("trend_hours", "trend_cost_of_merge")
# With less than this in one of two years, a change is only chance.
ENOUGH = 10


@dataclass(frozen=True)
class Growth:
    """One number in the years. `years` stops each year at the same day, and `quarters` has four values for a year.

    `counts` tells how many things each value of a year comes from.
    """

    name: str
    labels: list[str]
    years: Trend
    quarters: Trend
    counts: list[float | None]

    def since(self, first: int) -> Growth:
        """Return the same number without the years before a place."""
        years = replace(self.years, values=self.years.values[first:])
        quarters = replace(self.quarters, values=self.quarters.values[first * QUARTERS :])
        return Growth(self.name, self.labels[first:], years, quarters, self.counts[first:])

    def since_first_value(self) -> Growth:
        """Return the same number without the years before its first value.

        A year can have a value that no quarter has: the cost is in one quarter, and the merges are in another.
        """
        quarters = batched(self.quarters.values, QUARTERS, strict=True)
        known = (any((year, *parts)) for year, parts in zip(self.years.values, quarters, strict=True))
        return self.since(list(known).index(True))


# ---------------------------------------------------------------- numbers


def last_years(book: Book, last: dt.date) -> list[Period]:
    """Return the last years, from the first one with work."""
    first = max(book.worked[0].year, last.year - YEARS + 1) if book.worked else last.year + 1
    return [periods.of_day(YEARLY, dt.date(year, 1, 1)) for year in range(first, last.year + 1)]


def quarters_of(years: Sequence[Period]) -> list[Period]:
    """Return every quarter of some years."""
    return [periods.of_day(QUARTERLY, dt.date(year.first.year, month, 1)) for year in years for month in (1, 4, 7, 10)]


def growths(name: str, book: Book, years: Sequence[Period], last: dt.date, texts: Texts) -> list[Growth]:
    """Return the numbers of a group that have a value."""
    labels, totals = [year.label for year in years], [book.until(year, last) for year in years]
    merges = [len(item.did("merged")) for item in totals]
    by_quarter = trends.trends_of([book.totals(quarter) for quarter in quarters_of(years)], texts)
    pairs = zip(trends.trends_of(totals, texts), by_quarter, strict=True)
    found = (Growth(name, labels, *pair, merges if pair[0].name in OF_MERGES else pair[0].values) for pair in pairs)
    return [growth.since_first_value() for growth in found if any(growth.years.values)]


def without_cards(found: list[Growth]) -> list[Growth]:
    """Return the numbers that a group can have."""
    return [growth for growth in found if growth.years.name != ONLY_IN_TOTAL]


def of_groups(context: Context, years: Sequence[Period], last: dt.date) -> Iterator[list[Growth]]:
    """Return the numbers of each group."""
    unnamed = context.texts.say("no_group")
    for name, part in groups.split(context.book, context.groups).items():
        yield without_cards(growths(name or unnamed, part, years, last, context.texts))


def of_context(context: Context, last: dt.date) -> list[list[Growth]]:
    """Return the numbers of each group with a value, and then of everything."""
    book, texts = context.book, context.texts
    years = last_years(book, last)
    whole = growths(texts.say("everything"), book, years, last, texts)
    return [found for found in (*of_groups(context, years, last), whole) if found]


# ---------------------------------------------------------------- charts


def can_compare(values: Sequence[float | None], counts: Sequence[float | None]) -> bool:
    """Tell if two years have a value that comes from enough things."""
    return len(values) == 2 and all(values) and min(count or 0 for count in counts) >= ENOUGH


def change(growth: Growth, place: int, texts: Texts) -> str:
    """Return the change from the year before, with a color when it is good or bad."""
    near = slice(max(place - 1, 0), place + 1)
    pair = replace(growth.years, values=growth.years.values[near])
    if not can_compare(pair.values, growth.counts[near]):
        return ""
    return f'<small class="{trends.judgment(pair)}">{html.text(texts.change(pair.ratio))}</small>'


def bar(value: float | None, top: float, trend: Trend) -> str:
    """Return the column of a quarter. A quarter with no value keeps its place."""
    if not value:
        return "<i></i>"
    return f'<i style="height:{max(value / top, 0.03):.0%}" title="{html.escape(trend.show(value))}"></i>'


def year_columns(growth: Growth) -> Iterator[str]:
    """Return the four columns of each year."""
    trend = growth.quarters
    top = max(value or 0 for value in trend.values) or 1
    for values in batched(trend.values, QUARTERS, strict=True):
        yield f"<p>{''.join(bar(value, top, trend) for value in values)}</p>"


def chart(growth: Growth, texts: Texts) -> str:
    """Return a box with one number: its quarters, and under them the value of each year."""
    trend = growth.years
    changes = (change(growth, place, texts) for place in range(len(growth.labels)))
    parts = zip(growth.labels, year_columns(growth), trend.values, changes, strict=True)
    years = "".join(
        f"<div>{columns}<span>{label}</span><b>{'–' if value is None else html.text(trend.show(value))}</b>{note}</div>"
        for label, columns, value, note in parts
    )
    title = html.text(texts.say(trend.name))
    return html.card(title[0].upper() + title[1:], [f'<div class="growth">{years}</div>'], trend.tone)


def section(found: Sequence[Growth], texts: Texts) -> list[str]:
    """Return the charts of a group."""
    return [html.block(f"<h2>{html.text(found[0].name)}</h2>"), html.cards(chart(growth, texts) for growth in found)]


# ---------------------------------------------------------------- notes


def large_days(book: Book, year: Period) -> Iterator[tuple[dt.date, int]]:
    """Return the days that have an unusual part of the cards of their year, with their cards."""
    least = max(MANY_CARDS, LARGE_SHARE * len(book.totals(year).cards))
    for date in book.worked:
        if date.year == year.first.year and (number := len(all_cards(book.days[date]))) >= least:
            yield date, number


def notes(context: Context, last: dt.date) -> list[str]:
    """Return what the reader must know to compare the years."""
    book, texts = context.book, context.texts

    def words(date: dt.date) -> dict[str, object]:
        return texts.date_words(periods.of_day(DAILY, date))

    measured = [texts.say("growth_cost", **words(book.measured))] if book.measured else []
    large = (found for year in last_years(book, last) for found in large_days(book, year))
    many = [texts.say("growth_cards", number=number, **words(date)) for date, number in large]
    return [texts.say("growth_note", **words(last)), *measured, *many]


def render(context: Context) -> list[str]:
    """Return the comparison as parts of the report. One year alone has nothing to compare."""
    today, texts = context.book.today, context.texts
    if len(last_years(context.book, today)) < 2:
        return []
    lines = "".join(map(html.paragraph, notes(context, today)))
    charts = [part for found in of_context(context, today) for part in section(found, texts)]
    return [html.block(f"<h2>{html.text(texts.say('growth_title'))}</h2>{lines}"), *charts]


def lines(period: Period, context: Context) -> list[str]:
    """Return the numbers of a year and of the ones before it as text."""
    if period.kind != YEARLY:
        return []
    last = min(period.last, context.book.today)
    found = [growth for numbers in of_context(context, last) for growth in numbers]
    return [*notes(context, last), *(line(growth, context.texts) for growth in found)]


def line(growth: Growth, texts: Texts) -> str:
    """Return one number in the years as text."""
    trend = growth.years
    values = ("–" if value is None else trend.show(value) for value in trend.values)
    pairs = zip(growth.labels, values, strict=True)
    return f"{growth.name}, {texts.say(trend.name)}: {', '.join(f'{year} {value}' for year, value in pairs)}"

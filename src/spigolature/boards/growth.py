"""The years side by side: a column for each year, and a small one for each quarter."""

import datetime as dt
from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, replace
from itertools import batched

from spigolature import groups, periods
from spigolature.boards import highlights, html, trends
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


@dataclass(frozen=True)
class Growth:
    """One number in the years. `quarters` has four values for a year.

    `changes` has the value to compare with the one of each year, or None when the two are not comparable.
    """

    name: str
    labels: list[str]
    years: Trend
    quarters: Trend
    changes: list[Trend | None]

    def since_first_value(self) -> Growth:
        """Return the same number without the years before its first value."""
        first = next(place for place, value in enumerate(self.years.values) if value)
        years = replace(self.years, values=self.years.values[first:])
        quarters = replace(self.quarters, values=self.quarters.values[first * QUARTERS :])
        return Growth(self.name, self.labels[first:], years, quarters, self.changes[first:])


# ---------------------------------------------------------------- numbers


def last_years(book: Book, last: dt.date) -> list[Period]:
    """Return the last years, from the first one with work."""
    first = max(book.worked[0].year, last.year - YEARS + 1) if book.worked else last.year + 1
    return [periods.of_day(YEARLY, dt.date(year, 1, 1)) for year in range(first, last.year + 1)]


def quarters_of(years: Sequence[Period]) -> list[Period]:
    """Return every quarter of some years."""
    return [periods.of_day(QUARTERLY, dt.date(year.first.year, month, 1)) for year in years for month in (1, 4, 7, 10)]


def changes_of(book: Book, year: Period, last: dt.date, texts: Texts) -> list[Trend | None]:
    """Return each number of a year after the one of the year before. An open year has the same days in both."""
    pair = [book.until(periods.before(year), min(year.last, last)), book.totals(year)]
    return [trend if trends.is_enough(trend, pair) else None for trend in trends.trends_of(pair, texts)]


def growths(name: str, book: Book, years: Sequence[Period], last: dt.date, texts: Texts) -> list[Growth]:
    """Return the numbers of a group that have a value."""
    labels = [year.label for year in years]
    by_year = trends.trends_of([book.totals(year) for year in years], texts)
    by_quarter = trends.trends_of([book.totals(quarter) for quarter in quarters_of(years)], texts)
    changes = zip(*(changes_of(book, year, last, texts) for year in years), strict=True)
    found = (Growth(name, labels, *parts) for parts in zip(by_year, by_quarter, map(list, changes), strict=False))
    return [growth.since_first_value() for growth in found if any(growth.years.values)]


def without_cards(found: list[Growth]) -> list[Growth]:
    """Return the numbers that a group can have."""
    return [growth for growth in found if growth.years.name != ONLY_IN_TOTAL]


def books_of(context: Context) -> dict[str, Book]:
    """Return the days of each group, by its name."""
    unnamed = context.texts.say("no_group")
    return {name or unnamed: book for name, book in groups.split(context.book, context.groups).items()}


def of_books(context: Context, books: Mapping[str, Book], last: dt.date) -> list[list[Growth]]:
    """Return the numbers of everything, and then of each group with a value."""
    texts, years = context.texts, last_years(context.book, last)
    whole = growths(texts.say("everything"), context.book, years, last, texts)
    parts = (without_cards(growths(name, book, years, last, texts)) for name, book in books.items())
    return [found for found in (whole, *parts) if found]


# ---------------------------------------------------------------- charts


def change(trend: Trend | None, texts: Texts) -> str:
    """Return the change from the year before, with a color when it is good or bad."""
    if trend is None:
        return ""
    return f'<small class="{trends.judgment(trend)}">{html.text(texts.change(trend.ratio))}</small>'


def show(value: float | None, trend: Trend) -> str:
    """Return a value as text."""
    return "–" if value is None else trend.show(value)


def bar(value: float | None, top: float, trend: Trend) -> str:
    """Return a column. A period with no value keeps its place."""
    if not value:
        return "<i></i>"
    return f'<i style="height:{max(value / top, 0.03):.0%}" title="{html.escape(trend.show(value))}"></i>'


def columns(trend: Trend, size: int, css: str) -> Iterator[str]:
    """Return the columns of each year. All of them have the same scale."""
    top = max(value or 0 for value in trend.values) or 1
    for values in batched(trend.values, size, strict=True):
        yield f'<p class="{css}">{"".join(bar(value, top, trend) for value in values)}</p>'


def year_columns(growth: Growth) -> Iterable[str]:
    """Return the column of each year. One year alone has nothing to compare."""
    return columns(growth.years, 1, "whole") if len(growth.labels) > 1 else [""]


def year_words(growth: Growth, texts: Texts) -> Iterator[str]:
    """Return the name, the value and the change of each year."""
    for label, value, pair in zip(growth.labels, growth.years.values, growth.changes, strict=True):
        note = change(pair, texts) or "<small></small>"
        yield f"<span>{label}</span><b>{html.text(show(value, growth.years))}</b>{note}"


def chart(growth: Growth, texts: Texts) -> str:
    """Return a box with one number: a column and a value for each year, and its quarters under them."""
    parts = (year_columns(growth), year_words(growth, texts), columns(growth.quarters, QUARTERS, "parts"))
    years = "".join(f"<div>{''.join(year)}</div>" for year in zip(*parts, strict=True))
    title = html.text(texts.say(growth.years.name))
    return html.card(title[0].upper() + title[1:], [f'<div class="growth">{years}</div>'], growth.years.tone)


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
    return [highlights.note(last, texts), texts.say("growth_note", **words(last)), *measured, *many]


def header(context: Context) -> str:
    """Return the title of the comparison, with its notes."""
    lines = "".join(map(html.paragraph, notes(context, context.book.today)))
    return html.block(f"<h2>{html.text(context.texts.say('growth_title'))}</h2>{lines}")


def render(context: Context) -> list[str]:
    """Return the comparison as parts of the report. One year alone has nothing to compare."""
    book, texts, books = context.book, context.texts, books_of(context)
    if len(last_years(book, book.today)) < 2:
        return []
    charts = [part for found in of_books(context, books, book.today) for part in section(found, texts)]
    return [header(context), highlights.render(books or {texts.say("everything"): book}, texts), *charts]


def lines(period: Period, context: Context) -> list[str]:
    """Return the numbers of a year and of the ones before it as text."""
    if period.kind != YEARLY:
        return []
    last = min(period.last, context.book.today)
    found = [growth for numbers in of_books(context, books_of(context), last) for growth in numbers]
    return [*notes(context, last), *(line(growth, context.texts) for growth in found)]


def line(growth: Growth, texts: Texts) -> str:
    """Return one number in the years as text."""
    trend = growth.years
    notes = (f" ({texts.change(pair.ratio)})" if pair else "" for pair in growth.changes)
    parts = zip(growth.labels, trend.values, notes, strict=True)
    years = ", ".join(f"{label} {show(value, trend)}{note}" for label, value, note in parts)
    return f"{growth.name}, {texts.say(trend.name)}: {years}"

"""What goes better and what goes worse, in words. The numbers decide it, and no model writes it."""

import datetime as dt
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import replace

from spigolature import periods
from spigolature.boards import html, trends
from spigolature.boards.trends import LESS, Trend
from spigolature.periods import ONE_DAY, YEARLY
from spigolature.texts import Texts
from spigolature.totals import Book, Totals

GOOD, BAD = "good", "bad"
TONES = {GOOD: "green", BAD: "red"}
OF_YEAR = ("trend_merged", "trend_hours", "trend_reviews")
# The AI cost has no history of a year yet for most users, so it compares two shorter times.
OF_RECENT = ("trend_cost", "trend_cost_of_merge")
RECENT = 90


def this_year(book: Book) -> list[Totals]:
    """Return the same days of the last year and of this one."""
    year = periods.of_day(YEARLY, book.today)
    return [book.until(periods.before(year), book.today), book.totals(year)]


def last_days(book: Book, end: dt.date) -> Totals:
    """Return the sums of the days that end on a day."""
    return book.between(end - ONE_DAY * (RECENT - 1), end)


def has_costs(book: Book) -> bool:
    """Tell if the cost has data for all the days to compare."""
    return book.measured is not None and book.measured <= book.today - ONE_DAY * (2 * RECENT - 1)


def recent(book: Book) -> list[Totals]:
    """Return the last days and as many days before them, when the cost has data for all of them."""
    ends = (book.today - ONE_DAY * RECENT, book.today)
    return [last_days(book, end) for end in ends] if has_costs(book) else []


def year_trends(pair: Sequence[Totals], texts: Texts) -> list[Trend]:
    """Return the numbers of a year that can go better or worse."""
    repos = [len({request.repo for request in totals.did("merged")}) for totals in pair]
    return [
        *(trend for trend in trends.trends_of(pair, texts) if trend.name in OF_YEAR),
        Trend("trend_slow", "yellow", [totals.slow_merge_hours for totals in pair], texts.duration, LESS),
        Trend("trend_repos", "purple", repos, "{:.0f}".format, LESS),
    ]


def recent_trends(pair: Sequence[Totals], texts: Texts) -> list[Trend]:
    """Return the costs of the last days. Here a higher cost is something to watch."""
    found = trends.trends_of(pair, texts) if pair else []
    return [replace(trend, better=LESS) for trend in found if trend.name in OF_RECENT]


def judged(book: Book, texts: Texts) -> Iterator[Trend]:
    """Return the numbers that come from enough things."""
    for pair, make in ((this_year(book), year_trends), (recent(book), recent_trends)):
        yield from (trend for trend in make(pair, texts) if trends.is_enough(trend, pair))


def sentence(trend: Trend, verdict: str, texts: Texts) -> str:
    """Return a change in words, with its two values."""
    before, now = map(trend.show, trend.values)
    return texts.say(f"{verdict}_{trend.name}", before=before, now=now, change=texts.change(trend.ratio))


def rows(verdict: str, books: Mapping[str, Book], texts: Texts) -> list[str]:
    """Return the sentences with a verdict, for each group."""
    found = ((name, trend) for name, book in books.items() for trend in judged(book, texts))
    lines = ((name, sentence(trend, verdict, texts)) for name, trend in found if trends.judgment(trend) == verdict)
    return [f'<div class="item"><div><b>{html.text(name)}</b> · {html.text(line)}</div></div>' for name, line in lines]


def render(books: Mapping[str, Book], texts: Texts) -> str:
    """Return a box with what goes better, and one with what goes worse."""
    boxes = (
        html.card(html.text(texts.say(f"highlights_{verdict}")), rows(verdict, books, texts), tone)
        for verdict, tone in TONES.items()
    )
    return html.cards(boxes)


def note(today: dt.date, texts: Texts) -> str:
    """Tell what the sentences compare."""
    return texts.say("highlights_note", year=today.year - 1, n=RECENT)

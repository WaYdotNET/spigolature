"""What goes better and what goes worse, in words. The numbers decide it, and no model writes it."""

import datetime as dt
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, replace

from spigolature.boards import html, trends
from spigolature.boards.parts import Context
from spigolature.boards.trends import LESS, Trend
from spigolature.periods import ONE_DAY, Period
from spigolature.texts import Texts
from spigolature.totals import Book, Totals

GOOD, BAD = "good", "bad"
TONES = {GOOD: "green", BAD: "red"}
OF_YEAR = ("trend_merged", "trend_hours", "trend_reviews")
# The AI cost has no history of some years yet for most users, so it compares two shorter times.
OF_RECENT = ("trend_cost", "trend_cost_of_merge")
RECENT = 60


@dataclass(frozen=True)
class Sentence:
    """One number in words, with its verdict."""

    verdict: str
    text: str


@dataclass(frozen=True)
class Path:
    """One number in some years. `same` has the same days of each year, and `whole` has all of them."""

    years: Sequence[Period]
    same: Trend
    whole: Trend
    solid: list[bool]

    def since(self, place: int) -> Trend:
        """Return the change from a year to the last one."""
        return replace(self.same, values=[self.same.values[place], self.same.values[-1]])

    @property
    def starts(self) -> list[int]:
        """Return the years that the last one can compare with."""
        return [place for place, enough in enumerate(self.solid[:-1]) if enough] if self.solid[-1] else []


# ---------------------------------------------------------------- years


def year_trends(history: Sequence[Totals], texts: Texts) -> list[Trend]:
    """Return the numbers of some years that can go better or worse."""
    repos = [len({request.repo for request in totals.did("merged")}) for totals in history]
    return [
        *(trend for trend in trends.trends_of(list(history), texts) if trend.name in OF_YEAR),
        Trend("trend_slow", "yellow", [totals.slow_merge_hours for totals in history], texts.duration, LESS),
        Trend("trend_repos", "purple", repos, "{:.0f}".format, LESS),
    ]


def paths(book: Book, years: Sequence[Period], texts: Texts) -> Iterator[Path]:
    """Return each number in the years."""
    same = [book.until(year, book.today) for year in years]
    whole = year_trends([book.totals(year) for year in years], texts)
    for days, full in zip(year_trends(same, texts), whole, strict=True):
        yield Path(years, days, full, trends.solid(days, same))


def decisive(path: Path) -> int:
    """Return the year that decides: the last one when it was better than now, or else the first one."""
    first, last = path.starts[0], path.starts[-1]
    return last if trends.judgment(path.since(last)) == BAD else first


def in_words(path: Path, texts: Texts) -> Sentence:
    """Return the values of the years, and the change from the year that decides."""
    place = decisive(path)
    pair, first = path.since(place), path.starts[0]
    values = " → ".join("–" if value is None else path.whole.show(value) for value in path.whole.values[first:])
    change = texts.say("change_from", change=texts.change(pair.ratio), year=path.years[place].label)
    return Sentence(trends.judgment(pair), f"{texts.say(f'say_{path.same.name}')}: {values}, {change}")


# ---------------------------------------------------------------- costs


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


def costs(book: Book, texts: Texts) -> Iterator[Sentence]:
    """Return the costs of the last days. Here a higher cost is something to watch."""
    pair = recent(book)
    found = trends.trends_of(pair, texts) if pair else []
    for trend in (replace(trend, better=LESS) for trend in found if trend.name in OF_RECENT):
        if trends.is_enough(trend, pair):
            values = " → ".join(map(trend.show, trend.values))
            yield Sentence(trends.judgment(trend), f"{texts.say(f'say_{trend.name}', n=RECENT)}: {values}")


# ---------------------------------------------------------------- boxes


def sentences(book: Book, years: Sequence[Period], texts: Texts) -> Iterator[Sentence]:
    """Return what the numbers of a group tell."""
    yield from (in_words(path, texts) for path in paths(book, years, texts) if path.starts)
    yield from costs(book, texts)


def verdict_box(verdict: str, found: Sequence[Sentence], texts: Texts) -> str:
    """Return the sentences with a verdict in their color."""
    lines = (sentence.text for sentence in found if sentence.verdict == verdict)
    rows = [f'<div class="line">{html.text(line)}</div>' for line in lines]
    return html.card(html.text(texts.say(f"highlights_{verdict}")), rows, f"verdict {TONES[verdict]}")


def render(years: Sequence[Period], context: Context) -> str:
    """Return a box with what goes better, what goes worse, and what the sentences compare."""
    texts = context.texts
    found = list(sentences(context.book, years, texts))
    boxes = "".join(verdict_box(verdict, found, texts) for verdict in TONES)
    title = texts.say("highlights_title", first=years[0].label, last=years[-1].label)
    note = texts.say("highlights_note", n=RECENT)
    return html.card(html.titled(title, note), [f'<div class="verdicts">{boxes}</div>'] if boxes else [])

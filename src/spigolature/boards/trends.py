"""A number with the ones before it."""

import statistics
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, replace

from spigolature.boards.html import escape, text
from spigolature.texts import Texts
from spigolature.totals import Totals

COMPARED = 4
SMALL_CHANGE = 0.1
LESS, SAME, MORE = -1, 0, 1
# These come from the merged requests of a period, so they are as good as the number of those requests.
OF_MERGES = ("trend_hours", "trend_slow", "trend_cost_of_merge")
# With less than this in one of two periods, a change is only chance.
ENOUGH = 10


@dataclass(frozen=True)
class Trend:
    """One number for each period, the last one is the current one. `better` tells which change is good.

    `note` tells what the current value counts, when it does not count everything.
    """

    name: str
    tone: str
    values: list[float | None]
    show: Callable[[float], str]
    better: int = SAME
    note: str = ""

    @property
    def now(self) -> float | None:
        """Return the current value."""
        return self.values[-1]

    @property
    def usual(self) -> float:
        """Return the mean of the values just before the current one."""
        known = [value for value in self.values[-1 - COMPARED : -1] if value is not None]
        return statistics.mean(known) if known else 0

    @property
    def ratio(self) -> float:
        """Return the change from the usual value: 0.5 is a half more."""
        return self.now / self.usual - 1


def trends_of(history: list[Totals], texts: Texts) -> list[Trend]:
    """Return the trends of some periods."""

    def count(action: str) -> list[int]:
        return [len(totals.did(action)) for totals in history]

    whole = "{:.0f}".format
    return [
        Trend("trend_merged", "green", count("merged"), whole, MORE),
        Trend("trend_hours", "yellow", [item.merge_hours for item in history], texts.duration, LESS),
        Trend("trend_reviews", "pink", count("reviewed"), whole, MORE),
        Trend("trend_cards", "purple", [len(item.cards) for item in history], whole),
        Trend("trend_cost", "cyan", [item.cost or None for item in history], texts.money),
        Trend("trend_cost_of_merge", "blue", [item.cost_of_merge for item in history], texts.money, LESS),
    ]


def review_trends(history: list[Totals], texts: Texts) -> list[Trend]:
    """Return the two parts of the time to merge, or nothing when no merged request had a review."""
    last = history[-1]
    note = texts.say("of_merged", n=len(last.reviewed_merges), all=len(last.did("merged")))
    waits = [item.review_wait_hours for item in history]
    afters = [item.after_review_hours for item in history]
    found = [
        Trend("trend_review_wait", "yellow", waits, texts.duration, LESS, note),
        Trend("trend_after_review", "orange", afters, texts.duration, LESS, note),
    ]
    return found if any(item.reviewed_merges for item in history) else []


def with_parts(history: list[Totals], texts: Texts) -> list[Trend]:
    """Return the trends of some periods, with the two parts of the time to merge in its place when they are known."""
    found = trends_of(history, texts)
    place = [trend.name for trend in found].index("trend_hours")
    found[place : place + 1] = review_trends(history, texts) or [found[place]]
    return found


def with_opened(found: Sequence[Trend], history: Sequence[Totals], texts: Texts) -> list[Trend]:
    """Add to the merged requests how many the user opened, because the open work grows when they are more."""
    opened = len(history[-1].did("opened"))
    note = texts.say("opened_too", n=opened) if opened else ""
    return [replace(trend, note=note) if trend.name == "trend_merged" else trend for trend in found]


def solid(trend: Trend, history: Sequence[Totals]) -> list[bool]:
    """Tell which values come from enough things."""
    counts = [len(totals.did("merged")) for totals in history] if trend.name in OF_MERGES else trend.values
    return [bool(value) and count >= ENOUGH for value, count in zip(trend.values, counts, strict=True)]


def is_enough(trend: Trend, pair: Sequence[Totals]) -> bool:
    """Tell if the two values of a change come from enough things."""
    return all(solid(trend, pair))


def judgment(trend: Trend) -> str:
    """Return the color of a change. A small one, and one that is not good or bad, has no color."""
    if abs(trend.ratio) < SMALL_CHANGE or trend.better == SAME:
        return ""
    return "good" if trend.ratio * trend.better > 0 else "bad"


def judged_change(trend: Trend, usual: str) -> str:
    """Return the usual value with the direction and the color of the change."""
    arrow = "↑" if trend.ratio > 0 else "↓"
    return f'<small class="{judgment(trend)}">{arrow} {usual}</small>'


def change(trend: Trend, texts: Texts, judged: bool) -> str:
    """Return the usual value. With `judged`, an arrow and a color tell if the change is good."""
    if not trend.usual or trend.now is None:
        return ""
    usual = text(texts.say("usual", value=trend.show(trend.usual)))
    return judged_change(trend, usual) if judged else f"<small>{usual}</small>"


def has_history(trend: Trend) -> bool:
    """Tell if a number has more than one value to compare."""
    return sum(map(bool, trend.values)) > 1


def value_text(trend: Trend, value: float | None) -> str:
    """Return a value as a text. A period with nothing to measure has a dash, and not a zero."""
    return "–" if value is None else trend.show(value)


def columns(trend: Trend) -> str:
    """Return a small column for each value."""
    top = max((value for value in trend.values if value), default=1)
    bars = (
        f'<i style="height:{max((value or 0) / top, 0.03):.0%}" title="{escape(value_text(trend, value))}"></i>'
        for value in trend.values
    )
    return f'<div class="columns">{"".join(bars)}</div>'


def tile(trend: Trend, texts: Texts, judged: bool) -> str:
    """Return the current value with its history. A number that never had a value has no tile."""
    if not any(trend.values):
        return ""
    note = f"<small>{text(trend.note)}</small>" if trend.note else ""
    words = f"<span>{text(texts.say(trend.name))}</span>{change(trend, texts, judged)}{note}"
    bars = columns(trend) if has_history(trend) else ""
    return f'<div class="tile {trend.tone}"><b>{value_text(trend, trend.now)}</b>{words}{bars}</div>'


def tiles(shown: Iterable[Trend], texts: Texts, judged: bool) -> str:
    """Return some trends side by side, or nothing when none has a value."""
    content = "".join(tile(trend, texts, judged) for trend in shown)
    return f'<div class="tiles">{content}</div>' if content else ""

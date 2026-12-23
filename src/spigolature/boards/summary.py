"""The last years on one sheet: the numbers of each year, how they move, and what works."""

from collections.abc import Iterator, Sequence
from dataclasses import replace

from spigolature.boards import highlights, html, trends
from spigolature.boards import period as period_board
from spigolature.boards.parts import Context
from spigolature.boards.trends import Trend
from spigolature.periods import Period
from spigolature.texts import Texts
from spigolature.totals import Totals

YEARS = 3
# The costs have no history of some years, so they are only in the numbers of their year.
MEASURES = ("trend_merged", "trend_commits", "trend_reviews", "trend_cards", "trend_hours")


def year_row(year: Period, context: Context) -> str:
    """Return the numbers of a year, the same as in its own page."""
    facts = html.paragraph(period_board.facts(year, context.book.totals(year), context))
    name = html.text(year.label)
    # The page of a year has everything, so its numbers are not the ones of a group.
    if not context.book.is_part:
        name = html.note_link(context.links.target(year), name)
    header = html.block(f'<header class="of-year"><h1>{name}</h1>{facts}</header>')
    return f"{header}\n\n{period_board.tiles(year, context)}"


# ---------------------------------------------------------------- how the numbers move


def measures(totals: Sequence[Totals], texts: Texts) -> list[Trend]:
    """Return the numbers that have a value in more than one year."""
    commits = Trend("trend_commits", "orange", [item.commits for item in totals], "{:.0f}".format)
    found = {trend.name: trend for trend in (commits, *trends.trends_of(list(totals), texts))}
    return [found[name] for name in MEASURES if trends.has_history(found[name])]


def legend_row(trend: Trend, texts: Texts) -> str:
    """Return the name of a number with its value in each year."""
    values = " → ".join("–" if value is None else trend.show(value) for value in trend.values)
    return f'<div><i class="{trend.tone}"></i>{html.text(texts.say(trend.name))}: <b>{html.text(values)}</b></div>'


def as_shares(trend: Trend) -> Trend:
    """Return the values as parts of the largest one, because a time and a count have no common scale."""
    top = max(value or 0 for value in trend.values)
    return replace(trend, values=[(value or 0) / top for value in trend.values])


def year_bars(place: int, shares: Sequence[Trend]) -> str:
    """Return the bars of a year, one for each number."""
    heights = ((trend.tone, max(trend.values[place], 0.02)) for trend in shares)
    return "".join(f'<i class="{tone}" style="height:{height:.0%}"></i>' for tone, height in heights)


def movement(years: Sequence[Period], context: Context) -> str:
    """Return a box with the numbers of each year side by side."""
    texts = context.texts
    found = measures([context.book.totals(year) for year in years], texts)
    shares = [as_shares(trend) for trend in found]
    bars = "".join(f"<div><p>{year_bars(n, shares)}</p><span>{year.label}</span></div>" for n, year in enumerate(years))
    rows = "".join(legend_row(trend, texts) for trend in found)
    body = f'<div class="movement"><div class="lines">{rows}</div><div class="bars">{bars}</div></div>'
    return html.card(html.titled(texts.say("movement_title"), texts.say("movement_note")), [body] if found else [])


def render(years: Sequence[Period], context: Context) -> Iterator[str]:
    """Return the sheet: a row for each year, then the two boxes."""
    shown = years[-YEARS:]
    yield from (year_row(year, context) for year in shown)
    yield html.cards([movement(shown, context), highlights.render(shown, context)])

"""The report: the years side by side, then every week, month and year in tables."""

from collections.abc import Sequence
from itertools import groupby

from spigolature import periods
from spigolature.boards import growth, html
from spigolature.boards.parts import Context
from spigolature.periods import MONTHLY, WEEKLY, YEARLY, Period
from spigolature.texts import Texts

RECENT = 12
COLUMNS = ("cards", "change", "commits", "merged", "repos", "sessions", "worked")


def worked(kind: str, context: Context) -> list[Period]:
    """Return the periods of a kind with work, the oldest first."""
    return list(dict.fromkeys(periods.of_day(kind, date) for date in context.book.worked))


def signed(number: int) -> str:
    """Return a difference with its sign."""
    return f"{number:+d}" if number else "0"


def change(period: Period, context: Context) -> str:
    """Return the difference of cards from the period before. A period that is not complete has no difference."""
    book = context.book
    before = book.previous(period)
    if book.is_open(period) or before is None:
        return "–"
    return signed(len(book.totals(period).cards) - len(book.totals(before).cards))


def row(period: Period, context: Context) -> str:
    """Return the numbers of a period."""
    totals = context.book.totals(period)
    name = html.note_link(context.links.target(period), html.text(context.texts.short_period(period)))
    values = (totals.commits, len(totals.did("merged")), len(totals.repos), totals.sessions, totals.days)
    numbers = "".join(f"<td>{value}</td>" for value in (len(totals.cards), change(period, context), *values))
    return f"<tr><th>{name}</th>{numbers}</tr>"


def table(found: Sequence[Period], context: Context) -> str:
    """Return some periods as a table, the newest first."""
    head = "".join(f"<th>{html.text(context.texts.say(f'column_{name}'))}</th>" for name in COLUMNS)
    rows = "".join(row(period, context) for period in reversed(found))
    return f"<table><thead><tr><th></th>{head}</tr></thead><tbody>{rows}</tbody></table>" if found else ""


def year_list(year: str, found: Sequence[Period], context: Context) -> str:
    """Return the months and the weeks of a year as a closed list."""
    by_kind = [[period for period in found if period.kind == kind] for kind in (MONTHLY, WEEKLY)]
    lines = [f'<div class="spigo">{table(group, context)}</div>' for group in by_kind if group]
    return html.callout("report", year, lines)


def recent(kind: str, context: Context) -> str:
    """Return the last periods of a kind."""
    title = html.text(context.texts.say(f"recent_{kind}", n=RECENT))
    content = table(worked(kind, context)[-RECENT:], context)
    return html.block(f"<h2>{title}</h2>{content}" if content else "")


def header(texts: Texts) -> str:
    """Return the title."""
    return html.block(f"<header><h1>{html.text(texts.say('report_title'))}</h1></header>")


def all_years(context: Context) -> str:
    """Return the sums of the years."""
    return html.block(table(worked(YEARLY, context), context))


def render(context: Context) -> str:
    """Return the report."""
    every = sorted(
        (*worked(MONTHLY, context), *worked(WEEKLY, context)), key=lambda period: period.label[:4], reverse=True
    )
    years = groupby(every, key=lambda period: period.label[:4])
    lists = [year_list(year, sorted(found, key=lambda period: period.first), context) for year, found in years]
    tables = [all_years(context), recent(WEEKLY, context), recent(MONTHLY, context)]
    return html.page([header(context.texts), *growth.render(context), *tables, *lists])

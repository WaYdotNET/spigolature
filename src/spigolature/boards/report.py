"""The report: the years side by side, then every week, month and year in tables."""

from collections.abc import Sequence
from dataclasses import replace
from itertools import groupby

from spigolature import links, periods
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


def closed_table(title: str, found: Sequence[Period], context: Context) -> str:
    """Return some periods as a closed table."""
    return html.callout("report", title, [html.block(table(found, context))] if found else [])


def recent(kind: str, context: Context) -> str:
    """Return the last periods of a kind."""
    return closed_table(context.texts.say(f"recent_{kind}", n=RECENT), worked(kind, context)[-RECENT:], context)


def tabs(names: Sequence[str], current: str, texts: Texts) -> str:
    """Return the links to the report of everything and to the one of each group."""
    if not names:
        return ""
    links_to = {"": texts.say("everything"), **{name: name for name in names}}
    items = (
        html.note_link(links.report(name), html.text(title), "here" if name == current else "")
        for name, title in links_to.items()
    )
    return f"<nav>{''.join(items)}</nav>"


def header(names: Sequence[str], current: str, texts: Texts) -> str:
    """Return the title, with the links to the other reports."""
    title = html.text(texts.say("report_title"))
    return html.block(f"<header><h1>{title}</h1>{tabs(names, current, texts)}</header>")


def all_years(context: Context) -> str:
    """Return the sums of the years."""
    return closed_table(context.texts.say("every_year"), worked(YEARLY, context), context)


def tables(context: Context) -> list[str]:
    """Return every week, month and year in closed tables."""
    every = sorted(
        (*worked(MONTHLY, context), *worked(WEEKLY, context)), key=lambda period: period.label[:4], reverse=True
    )
    years = groupby(every, key=lambda period: period.label[:4])
    lists = [year_list(year, sorted(found, key=lambda period: period.first), context) for year, found in years]
    return [all_years(context), recent(WEEKLY, context), recent(MONTHLY, context), *lists]


def render(context: Context) -> str:
    """Return the report of everything."""
    names = list(growth.books_of(context))
    return html.page([header(names, "", context.texts), *growth.render(context), *tables(context)])


def render_groups(context: Context) -> dict[str, str]:
    """Return the report of each group. The tables link the pages of everything, so they are only in the first one."""
    books = growth.books_of(context)
    return {
        name: html.page([header(list(books), name, context.texts), *growth.render(replace(context, book=book))])
        for name, book in books.items()
    }

"""The board of a week, a month, a quarter or a year."""

from collections.abc import Iterable

from spigolature import periods
from spigolature.boards import html, parts, trends
from spigolature.boards.parts import Context
from spigolature.boards.trends import Trend
from spigolature.days import Document
from spigolature.periods import Period
from spigolature.texts import Texts
from spigolature.totals import Totals

HISTORY = 8
REPOS = 8
OPEN = ("draft", "approved", "in-progress", "on-hold")


def facts(period: Period, totals: Totals, context: Context) -> str:
    """Return the small numbers of the header, without the zeros. A period that is not complete says it."""
    texts = context.texts
    numbers = {
        "worked": totals.days,
        "commits": totals.commits,
        "repos": len(totals.repos),
        "sessions": totals.sessions,
    }
    state = texts.say("not_complete") if context.book.is_open(period) else ""
    return " · ".join(filter(None, (state, parts.counts(numbers, texts) or texts.say("no_work"))))


def tiles_of(shown: Iterable[Trend], period: Period, context: Context) -> str:
    """Return some numbers of a period. A period that is not complete has no judgment."""
    return html.block(trends.tiles(shown, context.texts, judged=not context.book.is_open(period)))


def tiles(period: Period, context: Context) -> str:
    """Return the numbers of a period with the ones before it."""
    return tiles_of(trends.trends_of(context.book.history(period, HISTORY), context.texts), period, context)


def tiles_with_opened(period: Period, context: Context) -> str:
    """Return the same numbers for the board of the period, with the opened requests next to the merged ones."""
    history = context.book.history(period, HISTORY)
    shown = trends.with_opened(trends.trends_of(history, context.texts), history, context.texts)
    return tiles_of(shown, period, context)


def child_card(period: Period, context: Context) -> str:
    """Return the commits of each part of a period, with a link to its board."""
    book, texts = context.book, context.texts
    children = [child for child in periods.children(period) if book.has(child)]
    counts = {child: book.totals(child).commits for child in children}
    top = max(counts.values(), default=0) or 1
    rows = [
        html.meter(html.note_link(context.links.target(child), html.text(texts.short_period(child))), count, top)
        for child, count in counts.items()
        if count
    ]
    return html.card(html.text(texts.say(f"parts_{period.kind}")), rows)


def document_card(documents: tuple[Document, ...], texts: Texts) -> str:
    """Return the documents of the period that are still open."""
    waiting = [document for document in documents if document.status in OPEN]
    rows = [html.item(parts.document_link(item), f"{item.type} · {item.status}") for item in waiting[-parts.ROWS :]]
    return html.card(html.text(texts.say("open_documents", n=len(waiting), all=len(documents))), rows)


def lists(period: Period, totals: Totals, texts: Texts) -> list[str]:
    """Return the closed lists of a week. A longer period has hundreds of records, and they are in its weeks."""
    if period.kind != periods.WEEKLY:
        return []
    requests = parts.request_list(texts.say("requests_title"), totals.requests)
    return [requests, parts.card_list(totals.cards, texts), parts.document_list(totals.documents, texts)]


def render(period: Period, context: Context) -> str:
    """Return the board of a period. Every number is a sum of the day files."""
    totals = context.book.totals(period)
    boxes = [
        child_card(period, context),
        parts.repo_card(totals.repos, context.texts, REPOS),
        document_card(totals.documents, context.texts),
        parts.usage_card(totals.usage, context),
    ]
    return html.page(
        [
            parts.header(period, facts(period, totals, context), (), context),
            tiles_with_opened(period, context),
            html.cards(boxes),
            *lists(period, totals, context.texts),
            context.reviews.get(period.label, ""),
        ]
    )

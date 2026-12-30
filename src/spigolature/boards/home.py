"""The home: what waits for the user, how the work goes, and the context."""

import datetime as dt
import math
import re
import statistics
from collections import Counter
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, replace
from functools import partial
from itertools import groupby
from urllib.parse import quote_plus

from spigolature import live, periods
from spigolature.boards import html, parts, ranking, trends
from spigolature.boards.parts import Context
from spigolature.boards.period import OPEN
from spigolature.days import Document, keys_in, titles_of
from spigolature.links import report as report_page
from spigolature.live import ASK, BROKEN, ENDINGS, READY, STALE, WAITING, Live, OpenCard, OpenRequest, OpenSession
from spigolature.periods import ONE_DAY, Period
from spigolature.texts import Texts
from spigolature.totals import Totals

ACTIVE_DAYS = 14
WEEKS = 8
AI_DAYS = 30
PEOPLE = 8
IN_PROGRESS = "in-progress"
# The days of a full bar. One wait of two years must not make all the other bars invisible.
FULL_BAR = 30
STALE_WORDS = "is:open is:pr author:@me archived:false draft:false"
# A slash that is not in parentheses.
PATH_MARK = re.compile(r"/(?![^()]*\))")


@dataclass(frozen=True)
class Home:
    """The data of the home."""

    context: Context
    live: Live
    now: dt.datetime

    @property
    def today(self) -> dt.date:
        """Return the day of the home."""
        return self.now.date()

    def say(self, key: str, **values: object) -> str:
        """Return a text."""
        return self.context.texts.say(key, **values)

    def records(self, box: str) -> list | None:
        """Return the live records of a box from every source, or None when no source has it."""
        found = [part.records for (_, name), part in self.live.items() if name == box]
        return [record for records in found for record in records] if found else None

    def last(self, days: int, windows_ago: int = 0) -> Totals:
        """Return the sums of the last days until yesterday, or of the same number of days before."""
        end = self.today - ONE_DAY * (days * windows_ago + 1)
        return self.context.book.totals(Period("window", f"{days}-{end}", end - ONE_DAY * (days - 1), end))

    def age(self, time: dt.datetime) -> int:
        """Return the full days from a time. It can come after the start of the scan, and then it is zero."""
        return max((self.now - time).days, 0)

    def days(self, number: int) -> str:
        """Return a number of days as a short text."""
        return self.say("days", n=number) if number else self.say("today")

    def ago(self, time: dt.datetime) -> str:
        """Return an age as a short text."""
        return self.days(self.age(time))


# ---------------------------------------------------------------- header


def tabs(home: Home) -> str:
    """Return the links to today and to the current periods."""
    links, day = home.context.links, home.today
    targets = {kind: links.target(periods.of_day(kind, day)) for kind in periods.KINDS}
    items = [html.note_link(target, html.text(home.say(f"tab_{kind}"))) for kind, target in targets.items()]
    report = html.note_link(report_page(home.context.opens), html.text(home.say("tab_report")))
    return f"<nav>{''.join(items)}{report}</nav>"


def data_time(home: Home) -> str:
    """Return the time of the oldest live data, with its day when it is not of today."""
    times = [part.at.astimezone(home.now.tzinfo) for part in home.live.values()]
    if not times:
        return ""
    oldest = min(times)
    key = "data_today" if oldest.date() == home.today else "data_old"
    return home.say(key, day=f"{oldest:%d/%m}", time=f"{oldest:%H:%M}")


def header(home: Home) -> str:
    """Return the date, the time of the data, the links and the sources that did not answer."""
    title = html.text(home.context.texts.period(periods.of_day(periods.DAILY, home.today)))
    failed = sorted({source for (source, _), part in home.live.items() if part.failed})
    alerts = (home.say("live_missing", source=home.say(f"source_{name}")) for name in failed)
    lines = "".join(f'<p class="alert">{html.text(alert)}</p>' for alert in alerts)
    return html.block(f"<header><h1>{title}</h1>{html.paragraph(data_time(home))}{tabs(home)}{lines}</header>")


# ---------------------------------------------------------------- what waits for the user


def waiting_sessions(home: Home) -> list[OpenSession]:
    """Return the sessions that wait for the user, the most urgent first, and then the longest wait.

    The last session with a title decides for the older ones, also when it works now: the user started the work again.
    """
    found = sorted(home.records("sessions") or (), key=lambda item: item.updated)
    last = {item.name: item for item in found}
    waiting = [item for item in last.values() if item.waits(home.now)]
    return sorted(waiting, key=lambda item: (ENDINGS.index(item.ending), item.updated))


def longest_first(requests: Iterable[OpenRequest]) -> list[OpenRequest]:
    """Return the requests with the longest wait first, and the ones with no known start at the end."""
    return sorted(requests, key=lambda item: item.since.timestamp() if item.since else math.inf)


def active_reviews(home: Home) -> list[OpenRequest]:
    """Return the reviews that wait for the user. An old request with no news does not wait."""
    waiting = (item for item in home.records("reviews") or () if home.age(item.updated) <= ACTIVE_DAYS)
    return longest_first(item for item in waiting if not item.for_team)


def by_step(home: Home) -> dict[str, list[OpenRequest]]:
    """Group the open requests of the user by what they need."""
    groups: dict[str, list[OpenRequest]] = {step: [] for step in live.STEPS}
    for request in longest_first(home.records("open") or ()):
        groups[request.step(home.now)].append(request)
    return groups


def number(tone: str, value: int, name: str, detail: str) -> str:
    """Return one number that asks for an action, or nothing when there is nothing to do."""
    return number_of(tone, value, html.text(name), detail)


def number_of(tone: str, value: int, label: str, detail: str) -> str:
    """Return the same number with a label in HTML."""
    words = f"<span>{label}</span><small>{html.text(detail)}</small>"
    return f'<div class="tile {tone}"><b>{value}</b>{words}</div>' if value else ""


def session_number(home: Home) -> str:
    """Return the number of sessions that wait for the user."""
    return number("blue", len(waiting_sessions(home)), home.say("sessions_wait"), home.say("sessions_wait_why"))


def review_number(home: Home) -> str:
    """Return the number of reviews to do."""
    team = sum(item.for_team and home.age(item.updated) <= ACTIVE_DAYS for item in home.records("reviews") or ())
    detail = home.say("reviews_team", n=team) if team else home.say("reviews_direct")
    return number("pink", len(active_reviews(home)), home.say("reviews_todo"), detail)


def stale_search(home: Home) -> str:
    """Return the address of the requests with no news on GitHub, the oldest first."""
    limit = live.stale_limit(home.now).astimezone(dt.UTC)
    words = f"{STALE_WORDS} updated:<={limit:%Y-%m-%dT%H:%M:%SZ} sort:updated-asc"
    return f"https://github.com/pulls?q={quote_plus(words)}"


def stale_label(home: Home) -> str:
    """Return the name of the requests with no news. With GitHub, it is a link, because the home has no list."""
    name = html.text(home.say("step_stale"))
    if ("github", "open") not in home.live:
        return name
    hints = [home.say("stale_hint"), home.say("stale_hint_gitlab") if ("gitlab", "open") in home.live else ""]
    return html.link(stale_search(home), name, hint=" ".join(filter(None, hints)))


def change_numbers(home: Home) -> str:
    """Return the number of requests to merge, to repair and with no news."""
    groups, days = by_step(home), live.STALE_DAYS
    return "".join(
        [
            number("green", len(groups[READY]), home.say("step_ready"), home.say("step_ready_why")),
            number("yellow", len(groups[BROKEN]), home.say("step_broken"), home.say("step_broken_why")),
            number_of("muted", len(groups[STALE]), stale_label(home), home.say("step_stale_why", n=days)),
        ]
    )


def can_trace(home: Home) -> bool:
    """Tell if a source gives texts that can name a card."""
    days = home.context.book.days.values()
    return home.records("open") is not None or any(day.commits or day.requests or day.sessions for day in days)


def traced_keys(home: Home) -> set[str]:
    """Return the keys in the texts of the last days, and in the open requests of the user.

    A key in small letters is a trace too. Another word can then look like a key, but no card has it.
    """
    days, first = home.context.book.days, home.today - ONE_DAY * (ACTIVE_DAYS - 1)
    texts = [text for date, day in days.items() if first <= date <= home.today for text in titles_of(day)]
    return keys_in(text.upper() for text in (*texts, *(item.title for item in home.records("open") or ())))


def is_new(card: OpenCard, home: Home) -> bool:
    """Tell if the work on a card started in the last days."""
    return card.started is not None and home.age(card.started) < ACTIVE_DAYS


def oldest_first(home: Home) -> list[OpenCard]:
    """Return the cards in progress of the user, the oldest change first."""
    return sorted(home.records("cards") or (), key=lambda card: card.updated)


def cards_with_no_trace(home: Home) -> list[OpenCard]:
    """Return the cards that no work names, the oldest change first.

    The date of the last change is not a trace, because a bulk change moves it.
    """
    if not can_trace(home):
        return []
    traced = traced_keys(home)
    return [card for card in oldest_first(home) if card.key not in traced and not is_new(card, home)]


def still_cards(home: Home) -> str:
    """Return how many cards nobody works on. With no source of traces, only their last change can tell it."""
    if can_trace(home):
        name, count = "cards_no_trace", len(cards_with_no_trace(home))
    else:
        name, count = "cards_still", sum(home.age(card.updated) > ACTIVE_DAYS for card in home.records("cards") or ())
    return home.say(name, n=count, days=ACTIVE_DAYS) if count else ""


def card_number(home: Home) -> str:
    """Return the number of cards in progress."""
    return number("purple", len(home.records("cards") or ()), home.say("cards_now"), still_cards(home))


# ---------------------------------------------------------------- where the work waits


@dataclass(frozen=True)
class Wait:
    """One row. `days` is None when nobody tells when the wait started: then the row has no time and no bar.

    `hint` is the complete note, for a note that can be too long.
    """

    content: str
    note: str
    days: int | None = None
    hint: str = ""


@dataclass(frozen=True)
class Queue:
    """What waits for the same reason, in the order of the page, which shows only the first rows.

    `name` is the key of its title in the language files.
    """

    name: str
    tone: str
    waits: list[Wait]
    rows: int = 3

    @property
    def shown(self) -> list[Wait]:
        """Return the waits that the page shows."""
        return self.waits[: self.rows]


def moment(time: dt.datetime, home: Home) -> str:
    """Return the hour of a moment, with its day when it is not today. An age is wrong some minutes after the scan."""
    local = time.astimezone(home.now.tzinfo)
    key = "moment_today" if local.date() == home.today else "moment_day"
    return home.say(key, day=f"{local:%d/%m}", time=f"{local:%H:%M}")


def session_wait(session: OpenSession, home: Home) -> Wait:
    """Return a session with its project, its tool, how it ended and when."""
    tool, how = home.say(f"source_{session.tool}"), home.say(f"ending_{session.ending}")
    title = html.text(session.title or home.say("no_title"))
    return Wait(f"<span>{title}</span>", f"{session.project} · {tool} · {how} · {moment(session.updated, home)}")


def request_waits(
    requests: Sequence[OpenRequest], home: Home, note: Callable[[OpenRequest], str] = lambda _item: ""
) -> list[Wait]:
    """Return a row for each request, with its number and what is important about it."""
    names = parts.short_names(item.repo for item in requests)
    return [
        Wait(
            html.link(item.url, html.text(item.title)),
            " · ".join(filter(None, (f"{names[item.repo]}#{item.number}", note(item)))),
            home.age(item.since) if item.since else None,
        )
        for item in requests
    ]


def short_check(name: str) -> str:
    """Return the last part of the path of a check. A matrix can have a path too, in its parentheses."""
    return PATH_MARK.split(name)[-1].strip()


def red_note(red: Sequence[str]) -> str:
    """Return the name of the first red check, and how many more there are."""
    others = f" +{len(red) - 1}" if len(red) > 1 else ""
    return f"{short_check(red[0])}{others}"


def repair_wait(request: OpenRequest, wait: Wait, home: Home) -> Wait:
    """Put what stops a request before its number, because the end of a long note is only in the hint."""
    if request.problem == live.CHECKS and request.red:
        reason, complete = red_note(request.red), ", ".join(request.red)
    else:
        reason = complete = home.say(f"problem_{request.problem}")
    return replace(wait, note=f"{reason} · {wait.note}", hint=f"{complete} · {wait.note}")


def repair_waits(requests: Sequence[OpenRequest], home: Home) -> list[Wait]:
    """Return a row for each request to repair."""
    waits = request_waits(requests, home)
    return [repair_wait(request, wait, home) for request, wait in zip(requests, waits, strict=True)]


def session_queues(home: Home) -> list[Queue]:
    """Return the sessions that wait for the user."""
    return [Queue("sessions_column", "blue", [session_wait(session, home) for session in waiting_sessions(home)])]


def review_queues(home: Home) -> list[Queue]:
    """Return the reviews that wait for the user."""
    return [Queue("reviews_todo", "pink", request_waits(active_reviews(home), home, lambda item: item.author))]


def change_queues(home: Home) -> list[Queue]:
    """Return the requests that need a reviewer, the ones to merge and the ones to repair."""
    groups = by_step(home)
    ask = request_waits(groups[ASK], home)
    ready = request_waits(groups[READY], home)
    broken = repair_waits(groups[BROKEN], home)
    return [
        Queue("step_ask", "orange", ask),
        Queue("step_ready", "green", ready),
        Queue("step_broken", "yellow", broken),
    ]


def others_queues(home: Home) -> list[Queue]:
    """Return the requests of the user that wait for other people. An approved one waits only for its checks."""
    waits = request_waits(by_step(home)[WAITING], home, lambda item: home.say("checks_run") if item.approved else "")
    return [Queue("step_waiting", "cyan", waits, rows=5)]


# The boxes of the config that are in the same box of the home, with what waits for the user in each one.
YOURS = {"sessions": session_queues, "reviews": review_queues, "changes": change_queues}
OTHERS = {"changes": others_queues}


def queues(kinds: dict[str, Callable[[Home], list[Queue]]], boxes: Sequence[str], home: Home) -> list[Queue]:
    """Return what waits in the boxes that are on."""
    return [queue for name, find in kinds.items() if name in boxes for queue in find(home) if queue.waits]


def wait_row(wait: Wait, home: Home) -> str:
    """Return a row, with its time and its bar when the start of the wait is known."""
    content = wait.content + html.note(wait.note, wait.hint)
    if wait.days is None:
        return html.wait(content)
    return html.wait(content, home.days(wait.days), min(wait.days / FULL_BAR, 1))


def turn(name: str, found: Sequence[Queue], home: Home) -> str:
    """Return who must act, with a column for each reason, or nothing when nothing waits.

    In a wide page, the two turns are parts of one grid, so all the columns have the same width.
    """
    if not found:
        return ""
    columns = []
    for queue in found:
        rows = "".join(wait_row(wait, home) for wait in queue.shown)
        hidden = len(queue.waits) - len(queue.shown)
        more = html.paragraph(home.say("waits_more", n=hidden) if hidden else "")
        columns.append(f'<div class="{queue.tone}"><h4>{html.text(home.say(queue.name))}</h4>{rows}{more}</div>')
    content = f"<h3>{html.text(home.say(name))}</h3>{html.grid(columns)}"
    return f'<div style="grid-column:span {len(found)}">{content}</div>'


def wait_box(boxes: Sequence[str], home: Home) -> str:
    """Return who must act, and from when. The bars of the two turns have the same scale."""
    yours, others = (queues(kinds, boxes, home) for kinds in (YOURS, OTHERS))
    content = turn("waits_yours", yours, home) + turn("waits_others", others, home)
    title = f"<h2>{html.text(home.say('waits_title'))}</h2>"
    return html.block(f'{title}<section class="card turns">{content}</section>' if content else "")


# ---------------------------------------------------------------- cards in progress


def card_row(card: OpenCard, note: str, home: Home) -> str:
    """Return a card with its state, its last change and a note."""
    words = filter(None, (card.key, card.status, home.ago(card.updated), note))
    return html.item(html.link(card.url, html.text(card.title)), " · ".join(words))


def card_box(home: Home) -> str:
    """Return the cards in progress. The ones with no trace are first, and then the last one that changed."""
    quiet = cards_with_no_trace(home)
    keys = {card.key for card in quiet}
    active = [card for card in reversed(oldest_first(home)) if card.key not in keys]
    shown = [*quiet, *active][: parts.ROWS]
    rows = [card_row(card, home.say("no_trace") if card.key in keys else "", home) for card in shown]
    return html.card(html.text(home.say("cards_now")), [html.grid(rows)] if rows else [], "purple")


# ---------------------------------------------------------------- context


def trend_box(home: Home) -> str:
    """Return the last seven days until yesterday, against the weeks before."""
    texts = home.context.texts
    history = [home.last(7, weeks_ago) for weeks_ago in reversed(range(WEEKS))]
    shown = trends.with_opened(trends.with_parts(history, texts), history, texts)
    tiles = trends.tiles(shown, texts, judged=True)
    note = html.text(home.say("trends_note", n=trends.COMPARED))
    return html.block(f"<h2>{html.text(home.say('trends_title'))} <small>{note}</small></h2>{tiles}" if tiles else "")


def day_rows(totals: Totals, texts: Texts) -> list[str]:
    """Return the numbers of a day as one line, without the zeros, and its merged requests."""
    numbers = {"commits": totals.commits, **{action: len(totals.did(action)) for action in parts.ACTIONS}}
    line = parts.counts({**numbers, "sessions": totals.sessions}, texts)
    return [html.paragraph(line), *parts.request_rows(totals.did("merged"), texts)]


def last_day_box(home: Home) -> str:
    """Return the last day with work, for the stand-up."""
    context = home.context
    day = context.book.near(periods.of_day(periods.DAILY, home.today), -1)
    if day is None:
        return ""
    title = html.note_link(context.links.target(day), html.text(context.texts.short_period(day)))
    rows = day_rows(context.book.totals(day), context.texts)
    return html.card(f"{title} · {html.text(home.say('stand_up'))}", rows)


def open_documents(home: Home) -> list[Document]:
    """Return the open documents, the newest first."""
    days = home.context.book.days
    every = (document for date in sorted(days, reverse=True) for document in days[date].documents)
    return [document for document in every if document.status in OPEN]


def document_box(home: Home) -> str:
    """Return the documents in progress, the newest first, and how many of the others are open."""
    waiting = open_documents(home)
    now = [document for document in waiting if document.status == IN_PROGRESS]
    others = Counter(document.status for document in waiting if document.status != IN_PROGRESS)
    line = html.paragraph(" · ".join(f"{count} {status}" for status, count in others.most_common()))
    rows = [html.item(parts.document_link(item), item.type) for item in now[: parts.ROWS]]
    return html.card(html.text(home.say("documents_now", n=len(now))), [line, *rows] if waiting else [])


def ranking_box(home: Home) -> str:
    """Return the ranking of the AI usage of the last days until yesterday."""
    window = ranking.Window(home.last(AI_DAYS).usage, home.last(AI_DAYS, 1).usage)
    return ranking.render(window, home.context, AI_DAYS)


def team_box(home: Home) -> str:
    """Return the number of cards in progress of each person. It is the work of now, and not a score."""
    cards = home.records("team")
    if not cards:
        return ""
    people = Counter(card.person or home.say("nobody") for card in cards).most_common(PEOPLE)
    rows = [html.meter(f"<span>{html.text(name)}</span>", count, people[0][1]) for name, count in people]
    return html.card(html.text(home.say("team_title", n=len(cards))), rows)


# ---------------------------------------------------------------- map of the year


def level(work: int, limits: list[float]) -> int:
    """Return the color of a day, from 0 for no work to 4 for the busiest quarter of the days."""
    return 1 + sum(work > limit for limit in limits) if work else 0


def day_works(home: Home, year: int) -> dict[dt.date, int]:
    """Return the commits and the requests of each day of a year with work."""
    book = home.context.book
    totals = {day: book.totals(periods.of_day(periods.DAILY, day)) for day in book.worked if day.year == year}
    return {day: item.commits + len(item.requests) for day, item in totals.items()}


def day_square(day: dt.date, work: int, limits: list[float], home: Home) -> str:
    """Return one day. A day with data has a color and a hint. A link for each day makes the page two times larger."""
    if day not in home.context.book.days:
        return "<i></i>"
    return f'<i class="l{level(work, limits)}" title="{home.say("day_work", day=f"{day:%d/%m}", n=work)}"></i>'


def month_block(first: dt.date, squares: dict[dt.date, str], name: str) -> str:
    """Return one month, with a column for each week."""
    days = periods.of_day(periods.MONTHLY, first).days
    content = "<u></u>" * first.weekday() + "".join(squares.get(day, "<i></i>") for day in days)
    return f"<div><b>{html.text(name)}</b><p>{content}</p></div>"


def year_squares(year: int, works: dict[dt.date, int], home: Home) -> str:
    """Return the twelve months."""
    limits = statistics.quantiles(works.values(), n=4) if len(works) > 1 else []
    days = periods.of_day(periods.YEARLY, dt.date(year, 1, 1)).days
    squares = {day: day_square(day, works.get(day, 0), limits, home) for day in days}
    names = enumerate(home.context.texts.words["months"], 1)
    return "".join(month_block(dt.date(year, number, 1), squares, name[:3]) for number, name in names)


def year_box(home: Home) -> str:
    """Return the days of the year. In the first days of January it shows the year that ended."""
    year = (home.today - ONE_DAY * 7).year
    works = day_works(home, year)
    title = html.text(home.say("year_title", n=len(works), year=year))
    content = [f'<div class="year">{year_squares(year, works, home)}</div>'] if works else []
    return html.block(html.card(title, content))


# ---------------------------------------------------------------- page

NUMBERS = {"sessions": session_number, "reviews": review_number, "changes": change_numbers, "cards": card_number}
SMALL = {
    "cards": card_box,
    "last_day": last_day_box,
    "documents": document_box,
    "team": team_box,
}
WIDE = {"trends": trend_box, "ai": ranking_box, "year": year_box}


def body(boxes: Sequence[str], home: Home) -> list[str]:
    """Return the boxes in the order of the config. The small ones that are near share a row.

    The boxes with something that waits are one box, in the place of the first one.
    """
    large = WIDE | {"waits": partial(wait_box, boxes)}
    order = dict.fromkeys("waits" if name in YOURS else name for name in boxes)
    sections = []
    for is_small, names in groupby(order, SMALL.__contains__):
        content = [(SMALL | large)[name](home) for name in names]
        sections += [html.cards(content)] if is_small else content
    return sections


def render(boxes: Sequence[str], home: Home) -> str:
    """Return the home."""
    numbers = "".join(NUMBERS[name](home) for name in boxes if name in NUMBERS)
    tiles = html.block(f'<div class="tiles">{numbers}</div>' if numbers else "")
    return html.page([header(home), tiles, *body(boxes, home)])

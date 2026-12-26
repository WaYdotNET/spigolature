"""The home: what waits for the user, how the work goes, and the context."""

import datetime as dt
import statistics
from collections import Counter
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from itertools import groupby

from spigolature import live, periods
from spigolature.boards import html, parts, ranking, trends
from spigolature.boards.parts import Context
from spigolature.boards.period import OPEN
from spigolature.days import Document
from spigolature.links import report as report_page
from spigolature.live import BROKEN, ENDINGS, READY, STALE, Live, OpenCard, OpenRequest, OpenSession
from spigolature.periods import ONE_DAY, Period
from spigolature.texts import Texts
from spigolature.totals import Totals

ACTIVE_DAYS = 14
WEEKS = 8
AI_DAYS = 30
PEOPLE = 8
IN_PROGRESS = "in-progress"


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
        """Return the full days from a time."""
        return (self.now - time).days

    def ago(self, time: dt.datetime) -> str:
        """Return an age as a short text."""
        days = self.age(time)
        return self.say("days", n=days) if days else self.say("today")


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
    """Return the sessions that wait for the user, the most urgent first.

    The last session with a title decides for the older ones, also when it works now: the user started the work again.
    """
    found = sorted(home.records("sessions") or (), key=lambda item: item.updated)
    last = {item.name: item for item in found}
    waiting = [item for item in last.values() if item.waits(home.now)]
    return sorted(waiting, key=lambda item: (ENDINGS.index(item.ending), item.age(home.now)))


def active_reviews(home: Home) -> list[OpenRequest]:
    """Return the reviews that wait for the user, the oldest first. An old request with no news does not wait."""
    waiting = [item for item in home.records("reviews") or () if home.age(item.updated) <= ACTIVE_DAYS]
    return sorted((item for item in waiting if not item.for_team), key=lambda item: item.opened)


def by_step(home: Home) -> dict[str, list[OpenRequest]]:
    """Group the open requests of the user by what they need, the last one that changed first."""
    groups: dict[str, list[OpenRequest]] = {step: [] for step in live.STEPS}
    for request in sorted(home.records("open") or (), key=lambda item: item.updated, reverse=True):
        groups[request.step(home.now)].append(request)
    return groups


def number(tone: str, value: int, name: str, detail: str) -> str:
    """Return one number that asks for an action, or nothing when there is nothing to do."""
    words = f"<span>{html.text(name)}</span><small>{html.text(detail)}</small>"
    return f'<div class="tile {tone}"><b>{value}</b>{words}</div>' if value else ""


def session_number(home: Home) -> str:
    """Return the number of sessions that wait for the user."""
    return number("blue", len(waiting_sessions(home)), home.say("sessions_wait"), home.say("sessions_wait_why"))


def review_number(home: Home) -> str:
    """Return the number of reviews to do."""
    team = sum(item.for_team and home.age(item.updated) <= ACTIVE_DAYS for item in home.records("reviews") or ())
    detail = home.say("reviews_team", n=team) if team else home.say("reviews_direct")
    return number("pink", len(active_reviews(home)), home.say("reviews_todo"), detail)


def change_numbers(home: Home) -> str:
    """Return the number of requests to merge, to repair and with no news."""
    groups = by_step(home)
    tones = {READY: "green", BROKEN: "yellow", STALE: "muted"}
    return "".join(
        number(tone, len(groups[step]), home.say(f"step_{step}"), home.say(f"step_{step}_why", n=live.STALE_DAYS))
        for step, tone in tones.items()
    )


def card_number(home: Home) -> str:
    """Return the number of cards in progress."""
    cards = home.records("cards") or []
    still = sum(home.age(card.updated) > ACTIVE_DAYS for card in cards)
    detail = home.say("cards_still", n=still, days=ACTIVE_DAYS) if still else ""
    return number("purple", len(cards), home.say("cards_now"), detail)


def request_rows(requests: Sequence[OpenRequest], note: Callable[[OpenRequest], str]) -> list[str]:
    """Return a row for each request, with its number and what is important about it."""
    names = parts.short_names(item.repo for item in requests)
    return [
        html.item(html.link(item.url, html.text(item.title)), f"{names[item.repo]}#{item.number} · {note(item)}")
        for item in requests[: parts.ROWS]
    ]


def moment(time: dt.datetime, home: Home) -> str:
    """Return the hour of a moment, with its day when it is not today. An age is wrong some minutes after the scan."""
    local = time.astimezone(home.now.tzinfo)
    key = "moment_today" if local.date() == home.today else "moment_day"
    return home.say(key, day=f"{local:%d/%m}", time=f"{local:%H:%M}")


def session_row(session: OpenSession, home: Home) -> str:
    """Return a session with its project, its tool, how it ended and when."""
    tool, how = home.say(f"source_{session.tool}"), home.say(f"ending_{session.ending}")
    note = f"{session.project} · {tool} · {how} · {moment(session.updated, home)}"
    return html.item(f"<span>{html.text(session.title or home.say('no_title'))}</span>", note)


def session_box(home: Home) -> str:
    """Return the sessions that wait for the user."""
    rows = [session_row(session, home) for session in waiting_sessions(home)[: parts.ROWS]]
    return html.card(html.text(home.say("sessions_wait")), rows, "blue")


def review_box(home: Home) -> str:
    """Return the reviews to do."""

    def note(item: OpenRequest) -> str:
        return f"{item.author} · {home.say('open_from', time=home.ago(item.opened))}"

    return html.card(html.text(home.say("reviews_todo")), request_rows(active_reviews(home), note), "pink")


def change_box(home: Home) -> str:
    """Return the requests to merge and the ones to repair."""
    groups = by_step(home)
    ready = request_rows(groups[READY], lambda item: home.say("last_news", time=home.ago(item.updated)))
    broken = request_rows(
        groups[BROKEN], lambda item: f"{home.say(f'problem_{item.problem}')} · {home.ago(item.updated)}"
    )
    boxes = html.card(html.text(home.say("step_ready")), ready, "green")
    return boxes + html.card(html.text(home.say("step_broken")), broken, "yellow")


def open_bar(home: Home) -> str:
    """Return all the open requests of the user as one bar."""
    counts = {step: len(items) for step, items in by_step(home).items() if items}
    total = sum(counts.values())
    if not total:
        return ""
    shares = [(f"{count} {home.say(f'step_{step}_short')}", count / total) for step, count in counts.items()]
    box = html.card(html.text(home.say("open_requests", n=total)), [parts.share_bar("", shares, percent=False)])
    return html.block(box)


def card_box(home: Home) -> str:
    """Return the cards in progress, the last one that changed first."""
    cards: list[OpenCard] = sorted(home.records("cards") or (), key=lambda card: card.updated, reverse=True)
    rows = [
        html.item(html.link(card.url, html.text(card.title)), f"{card.key} · {card.status} · {home.ago(card.updated)}")
        for card in cards[: parts.ROWS]
    ]
    return html.card(html.text(home.say("cards_now")), rows, "purple")


# ---------------------------------------------------------------- context


def trend_box(home: Home) -> str:
    """Return the last seven days until yesterday, against the weeks before."""
    texts = home.context.texts
    history = [home.last(7, weeks_ago) for weeks_ago in reversed(range(WEEKS))]
    tiles = trends.tiles(trends.trends_of(history, texts), texts, judged=True)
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
    """Return one day. A day with data is a link to it."""
    if day not in home.context.book.days:
        return "<i></i>"
    target = home.context.links.target(periods.of_day(periods.DAILY, day))
    return html.note_link(target, "", f"l{level(work, limits)}", home.say("day_work", day=f"{day:%d/%m}", n=work))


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
    "sessions": session_box,
    "reviews": review_box,
    "changes": change_box,
    "cards": card_box,
    "last_day": last_day_box,
    "documents": document_box,
    "team": team_box,
}
WIDE = {"trends": trend_box, "ai": ranking_box, "year": year_box}


def body(boxes: Sequence[str], home: Home) -> list[str]:
    """Return the boxes in the order of the config. The small ones that are near share a row."""
    sections = []
    for is_small, names in groupby(boxes, SMALL.__contains__):
        content = [(SMALL | WIDE)[name](home) for name in names]
        sections += [html.cards(content)] if is_small else content
    return sections


def render(boxes: Sequence[str], home: Home) -> str:
    """Return the home."""
    numbers = "".join(NUMBERS[name](home) for name in boxes if name in NUMBERS)
    tiles = html.block(f'<div class="tiles">{numbers}</div>' if numbers else "")
    return html.page([header(home), tiles, open_bar(home), *body(boxes, home)])

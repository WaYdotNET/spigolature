"""A vault with false data, for a first look and for the screenshots. The same day always gives the same vault."""

import datetime as dt
import random
from collections.abc import Callable, Sequence
from dataclasses import replace
from pathlib import Path

from spigolature import live, obsidian, scan, store, texts
from spigolature.boards import home as home_board
from spigolature.boards.parts import Context
from spigolature.config import BOXES
from spigolature.days import Card, Commit, Day, Document, Request, Session, Usage, merge_by_key
from spigolature.files import write_changed
from spigolature.links import FOLDER, HOME, Links
from spigolature.periods import ONE_DAY
from spigolature.totals import Book

DAYS = 1000
REPOS = ("shop/storefront", "shop/checkout-api", "shop/warehouse", "me/dotfiles")
WORK = (
    "add a filter by date to the orders",
    "show the stock on the product page",
    "retry a payment that the bank refused",
    "remove the old checkout",
    "send the invoice after the shipment",
    "make the search ignore the accents",
    "cache the list of the countries",
    "explain how to run the tests",
    "split the job of the nightly import",
    "keep the cart after the login",
)
KINDS = ("feat", "fix", "docs", "refactor", "perf")
PEOPLE = ("Ada", "Grace", "Linus", "Margaret")
MODELS = (("claude-opus-5", 9.0), ("claude-sonnet-5", 2.5), ("claude-haiku-4-5", 0.4))
ROLES = {"claude-opus-5": "main", "claude-sonnet-5": "subagent", "claude-haiku-4-5": "service"}
TOOLS = {"work": "omp", "personal": "claude"}
STATES = ("In Progress", "In Review", "Done")


class Maker:
    """Make the false records. `chance` has a fixed start, so the numbers are always the same."""

    def __init__(self, today: dt.date) -> None:
        self.today = today
        self.chance = random.Random(7)
        self.number = 100

    def moment(self, day: dt.date) -> dt.datetime:
        """Return a time in the hours of work."""
        return dt.datetime.combine(day, dt.time(9), dt.UTC) + dt.timedelta(minutes=self.chance.randrange(480))

    def subject(self) -> str:
        """Return the title of a change."""
        return f"{self.chance.choice(KINDS)}: {self.chance.choice(WORK)}"

    def commit(self, day: dt.date) -> Commit:
        """Return a commit."""
        self.number += 1
        repo = self.chance.choices(REPOS, (6, 4, 2, 1))[0]
        return Commit(repo, self.moment(day), f"{self.number:040x}", self.subject())

    def request(self, day: dt.date, *did: str) -> Request:
        """Return a pull request."""
        self.number += 1
        repo, merged = self.chance.choice(REPOS), self.moment(day)
        opened = merged - dt.timedelta(hours=self.chance.randrange(2, 60))
        url = f"https://example.com/{repo}/pull/{self.number}"
        request = Request(repo, self.number, self.subject(), url, opened, merged, did)
        return self.reviewed(request) if "merged" in did else replace(request, merged=None)

    def reviewed(self, request: Request) -> Request:
        """Return a merged pull request, most of the times with a first review."""
        if self.chance.random() < 0.3:
            return request
        wait = (request.merged - request.opened) * self.chance.uniform(0.4, 0.95)
        return replace(request, ready=request.opened, first_review=request.opened + wait)

    def card(self, state: str = "") -> Card:
        """Return a card."""
        key = f"SHOP-{self.chance.randrange(40, 400)}"
        title = self.chance.choice(WORK).capitalize()
        return Card(key, title, state or self.chance.choice(STATES), f"https://example.com/{key}")

    def cost(self, price: float, day: dt.date) -> float:
        """Return the cost of a model. It is higher in the last days, so the report has something to watch."""
        growth = 1.6 if self.today - day < ONE_DAY * 60 else 1
        return round(price * growth * self.chance.uniform(0.5, 3), 2)

    def model_usage(self, model: str, price: float, day: dt.date) -> Usage:
        """Return the usage of a model on a day."""
        tokens = [self.chance.randrange(10_000, 900_000) for _ in range(4)]
        area, _, project = self.chance.choice(REPOS).partition("/")
        cost, account = self.cost(price, day), self.chance.choice(("work", "personal"))
        return Usage(TOOLS[account], account, model, ROLES[model], area, project, 40, *tokens, cost)

    def usage(self, day: dt.date) -> list[Usage]:
        """Return the AI usage of a day."""
        return [self.model_usage(model, price, day) for model, price in self.chance.sample(MODELS, 2)]

    def actions(self, day: dt.date) -> list[Request]:
        """Return the pull requests of a day."""
        choices = (("opened",), ("merged",), ("merged", "opened"), ("reviewed",))
        return [self.request(day, *self.chance.choice(choices)) for _ in range(self.chance.randrange(1, 6))]

    def session(self, day: dt.date) -> Session:
        """Return a session with an agent."""
        project = self.chance.choice(REPOS).partition("/")[2]
        return Session("omp", f"{day}-{self.chance.random()}", project, self.chance.choice(WORK).capitalize())

    def document(self, day: dt.date) -> Document:
        """Return a document."""
        name = self.chance.choice(WORK).replace(" ", "-")
        state = self.chance.choices(("implemented", "in-progress", "draft"), (6, 2, 1))[0]
        return Document(f"plans/{day}-{name}", self.chance.choice(("plan", "spec")), state)

    def many(self, make: Callable, least: int, most: int) -> tuple:
        """Return some records."""
        return tuple(make() for _ in range(self.chance.randrange(least, most)))

    def day(self, date: dt.date) -> Day:
        """Return a day. A weekend has no work."""
        if date.weekday() > 4 or self.chance.random() < 0.05:
            return Day(date)
        return Day(
            date,
            commits=self.many(lambda: self.commit(date), 2, 16),
            requests=tuple(self.actions(date)),
            cards=merge_by_key((), self.many(self.card, 1, 5)),
            sessions=self.many(lambda: self.session(date), 1, 4),
            usage=tuple(self.usage(date)),
            documents=self.many(lambda: self.document(date), 0, 2),
        )


# ---------------------------------------------------------------- live data


def open_request(maker: Maker, days: int, **state: object) -> live.OpenRequest:
    """Return an open request that changed some days ago, and that waits from then."""
    date = maker.today - ONE_DAY * days
    found, changed = maker.request(date, "opened"), maker.moment(date)
    names = {name: getattr(found, name) for name in ("repo", "number", "title", "url", "opened")}
    author = maker.chance.choice(PEOPLE)
    return live.OpenRequest(**{**names, "author": author, "updated": changed, "since": changed, **state})


# Each request of the user, with the days from its last change.
OWN = (
    (1, {"approved": True}),
    (2, {"approved": True}),
    (1, {"problem": live.CHECKS, "red": ("ci/unit-test", "ci/lint")}),
    (3, {"problem": live.CONFLICT, "since": None}),
    (2, {}),
    (1, {"nobody_asked": True}),
    (6, {"nobody_asked": True}),
    (4, {"draft": True}),
    (45, {}),
)


def open_card(maker: Maker, days: int) -> live.OpenCard:
    """Return a card in progress that started some days ago."""
    person = maker.chance.choice((*PEOPLE, ""))
    changed, started = (maker.moment(maker.today - ONE_DAY * ago) for ago in (2, days))
    return live.OpenCard(*vars(maker.card("In Progress")).values(), person, changed, started)


def open_cards(maker: Maker, number: int) -> list[live.OpenCard]:
    """Return the cards in progress of a team. The first one started long ago, and nobody works on it."""
    return [open_card(maker, 30), *(open_card(maker, 5) for _ in range(number - 1))]


# Each session that waits for the user, with the hours from its last message.
WAITING = (
    ("omp", "storefront", WORK[1], live.QUESTION, 1),
    ("claude", "checkout-api", WORK[2], live.STOPPED, 5),
    ("omp", "dotfiles", WORK[7], live.FINISHED, 3),
)


def open_sessions(now: dt.datetime) -> list[live.OpenSession]:
    """Return the sessions that wait for the user."""
    return [
        live.OpenSession(tool, title, project, title.capitalize(), ending, now - dt.timedelta(hours=hours))
        for tool, project, title, ending, hours in WAITING
    ]


def live_data(maker: Maker, now: dt.datetime) -> live.Live:
    """Return what is open now."""
    team = open_cards(maker, 11)
    parts = {
        ("github", "open"): [open_request(maker, days, **state) for days, state in OWN],
        ("github", "reviews"): [open_request(maker, days) for days in (1, 2, 5)],
        ("jira", "cards"): team[:4],
        ("jira", "team"): team,
        ("omp", "sessions"): open_sessions(now),
    }
    return {key: live.Part(now, records) for key, records in parts.items()}


# ---------------------------------------------------------------- vault


def write_data(vault: Path, maker: Maker) -> Book:
    """Write the day files, and return all the days."""
    days = [maker.day(maker.today - ONE_DAY * back) for back in reversed(range(DAYS))]
    for day in days:
        store.save(vault / FOLDER, day)
    return Book({day.date: day for day in days}, maker.today)


def write_documents(vault: Path, book: Book) -> None:
    """Write a note for each document, so the links of the boards work."""
    for document in (document for day in book.days.values() for document in day.documents):
        write_changed(vault / f"{document.path}.md", f"---\ntype: {document.type}\nstatus: {document.status}\n---\n")


def make_context(vault: Path, book: Book, words: texts.Texts) -> Context:
    """Return what the boards need, with a group for work and one for personal projects."""
    accounts = {"work": "Work", "personal": "Personal"}
    groups = {words.say("group_work"): ("shop", "cards"), words.say("group_personal"): ("me",)}
    return Context(book, words, Links(vault, {}, words), accounts, groups=groups)


def make(vault: Path, languages: Sequence[str], now: dt.datetime) -> None:
    """Write a false vault with every board and the style."""
    maker, words = Maker(now.date()), texts.load(languages)
    book = write_data(vault, maker)
    context = make_context(vault, book, words)
    scan.write_boards(vault, context, min(book.days))
    scan.write_report(vault, context)
    scan.write_home(vault, BOXES, home_board.Home(context, live_data(maker, now), now))
    write_documents(vault, book)
    write_changed(vault / "Home.md", f"![[{HOME}]]\n")
    obsidian.install_style(vault)

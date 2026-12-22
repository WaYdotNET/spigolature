"""The parts that the sources of the coding agents share. They read local files, and only titles and numbers."""

import datetime as dt
import json
import re
import tomllib
from collections import Counter
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass, replace
from pathlib import Path
from typing import NamedTuple

from spigolature.config import Config
from spigolature.days import Session, Usage
from spigolature.sources import Answer, Scope

ACCOUNT_LENGTH = 8
AUTO = "auto"
NO_PRICE = (0, 0, 0, 0)
PRICES_FILE = Path(__file__).parents[1] / "prices.toml"


class Tokens(NamedTuple):
    """The tokens of one answer."""

    input: int
    output: int
    cache_read: int
    cache_write: int


@dataclass(frozen=True)
class Place:
    """Where an answer happened: the session with its folder and title, and who did the work."""

    session: str
    cwd: str
    role: str
    account: str
    title: str = ""


@dataclass(frozen=True)
class Reply:
    """One answer of a model. `cost` is None when the tool does not write it.

    `long_cache` has the tokens of `cache_write` that stay in the cache for one hour. They cost two times the input.
    """

    id: str
    time: str
    model: str
    tokens: Tokens
    cost: float | None
    place: Place
    long_cache: int = 0


type Found = Iterator[tuple[dict, Place]]


# ---------------------------------------------------------------- files


def changed_files(root: Path, since: dt.datetime) -> list[Path]:
    """Return the session files that changed from a moment, the main sessions first."""
    paths = (path for path in root.glob("*/**/*.jsonl") if path.stat().st_mtime >= since.timestamp())
    return sorted(paths, key=lambda path: (len(path.parts), str(path)))


def records(path: Path, wanted: re.Pattern[bytes]) -> Iterator[dict]:
    """Return the records of a session file on the lines that match. A line that is not complete is not a record."""
    with path.open("rb") as file:
        for line in filter(wanted.search, file):
            try:
                yield json.loads(line)
            except ValueError:
                continue


def read_replies(found: Found, read: Callable[[dict, Place], Reply]) -> tuple[list[Reply], int]:
    """Read each answer, and count the ones with a format that this version does not know."""
    replies, unknown = [], 0
    for record, place in found:
        try:
            replies.append(read(record, place))
        except KeyError, TypeError, AttributeError:
            unknown += 1
    return replies, unknown


# ---------------------------------------------------------------- projects and prices


def project_of(cwd: str, config: Config) -> tuple[str, str]:
    """Return the area and the project of a folder: the first two folders below a root of git."""
    path = Path(cwd)
    root = next((root for root in config.git.roots if path.is_relative_to(root)), None)
    parts = path.relative_to(root).parts if root else ()
    if len(parts) < 2:
        return "", path.name or "-"
    return parts[0], parts[1]


def list_prices() -> dict[str, list[float]]:
    """Return the price of one million tokens of each model."""
    return tomllib.loads(PRICES_FILE.read_text(encoding="utf-8"))["models"]


def list_prices_date() -> str:
    """Return the day of the list of prices."""
    return tomllib.loads(PRICES_FILE.read_text(encoding="utf-8"))["date"]


def dollars(tokens: Iterable[int], prices: Iterable[float]) -> float:
    """Return the price of some tokens. The list has the price of one million."""
    return sum(number * price for number, price in zip(tokens, prices, strict=True)) / 1e6


def price(reply: Reply, prices: dict[str, list[float]]) -> float:
    """Return the list price of an answer. A model with no price gives zero, and the answer has a warning for it."""
    if reply.cost is not None:
        return reply.cost
    price_of = Tokens(*prices.get(reply.model, NO_PRICE))
    more = 2 * price_of.input - price_of.cache_write
    return dollars((*reply.tokens, reply.long_cache), (*price_of, more))


# ---------------------------------------------------------------- records


def usage_rows(tool: str, replies: Iterable[Reply], scope: Scope) -> list[tuple[dt.date, Usage]]:
    """Add the answers by day, account, model, role and project."""
    prices, sums = list_prices(), {}
    for reply in replies:
        key = (
            scope.local(reply.time).date(),
            tool,
            reply.place.account,
            reply.model,
            reply.place.role,
            *project_of(reply.place.cwd, scope.config),
        )
        sums.setdefault(key, Counter()).update({**reply.tokens._asdict(), "messages": 1, "cost": price(reply, prices)})
    return [(date, usage_row(names, amounts)) for (date, *names), amounts in sums.items()]


def usage_row(names: list[str], amounts: Counter) -> Usage:
    """Return one row. Four decimals are enough for a cost, and they give the same file each time."""
    row = Usage(*names, *(amounts[name] for name in ("messages", *Tokens._fields)), 0.0)
    return replace(row, cost=round(amounts["cost"], 4))


def session_rows(tool: str, replies: Iterable[Reply], scope: Scope) -> list[tuple[dt.date, Session]]:
    """Return each main session on each day with an answer."""
    rows = {}
    for reply in replies:
        place = reply.place
        if place.role == "main":
            project = project_of(place.cwd, scope.config)[1]
            rows[scope.local(reply.time).date(), place.session] = Session(tool, place.session, project, place.title)
    return [(date, session) for (date, _), session in rows.items()]


def without_price(replies: Iterable[Reply]) -> list[str]:
    """Return the models that have no price in the list."""
    prices = list_prices()
    return sorted({reply.model for reply in replies if reply.cost is None and reply.model not in prices})


def warnings(tool: str, replies: list[Reply], unknown: int) -> list[tuple[str, dict]]:
    """Return what the cost does not have."""
    prices = [("model_no_price", {"model": model}) for model in without_price(replies)]
    return prices + ([("sessions_unknown", {"source": tool, "n": unknown})] if unknown else [])


def answer(tool: str, replies: list[Reply], unknown: int, scope: Scope) -> Answer:
    """Return the sessions and the usage of a tool. A session that a program started is not work of the user."""
    known = [reply for reply in replies if any(reply.tokens) and reply.place.role != AUTO]
    rows = {"usage": usage_rows(tool, known, scope), "sessions": session_rows(tool, known, scope)}
    return Answer(rows, warnings(tool, known, unknown))

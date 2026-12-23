"""A review of a quarter or of a year, that a model writes. It is off by default, because it sends the digest out."""

import datetime as dt
import json
import subprocess
from dataclasses import asdict, dataclass
from pathlib import Path

from spigolature import periods
from spigolature.boards import growth
from spigolature.boards.parts import Context
from spigolature.boards.period import OPEN
from spigolature.errors import SourceError
from spigolature.files import write_changed
from spigolature.periods import QUARTERLY, YEARLY, Period
from spigolature.texts import Texts
from spigolature.totals import Totals

KINDS = (QUARTERLY, YEARLY)
TIMEOUT = 900
MONDAY = 0
LINES = 150


@dataclass(frozen=True)
class Review:
    """The text of a model about a period. `final` is a review of a complete period."""

    period: str
    day: str
    final: bool
    text: str


def path(folder: Path, period: Period) -> Path:
    """Return the file of a review."""
    return folder / "data/reviews" / f"{period.label}.json"


def load(folder: Path, period: Period) -> Review | None:
    """Read a review."""
    file = path(folder, period)
    try:
        return Review(**json.loads(file.read_text(encoding="utf-8"))) if file.exists() else None
    except ValueError, TypeError:
        return None


def save(folder: Path, period: Period, review: Review) -> bool:
    """Write a review."""
    return write_changed(path(folder, period), json.dumps(asdict(review), ensure_ascii=False, indent=1) + "\n")


def is_due(old: Review | None, is_open: bool, today: dt.date) -> bool:
    """Tell if a period needs a review: the first one, one each Monday, and one after its end."""
    if old is None:
        return True
    is_new_week = today.weekday() == MONDAY and old.day != str(today)
    return is_new_week if is_open else not old.final


def records(totals: Totals) -> dict[str, list[str]]:
    """Return the work of a period as lines, by title."""
    merged = [f"- {item.repo}#{item.number} {item.title}" for item in totals.did("merged")]
    cards = [f"- {card.key} {card.title} ({card.status})" for card in totals.cards]
    waiting = [f"- {item.type} {item.path} ({item.status})" for item in totals.documents if item.status in OPEN]
    repos = [f"- {repo}: {count}" for repo, count in totals.repos.most_common(20)]
    return {"commits_title": repos, "merged_title": merged, "cards_title": cards, "documents_title": waiting}


def digest(period: Period, context: Context) -> str:
    """Return the work of a period as text for the model. A year comes with the numbers of the years before."""
    years, texts = [f"- {line}" for line in growth.lines(period, context)], context.texts
    parts = ({"growth_title": years} if years else {}) | records(context.book.totals(period))
    return "\n\n".join("\n".join([f"{texts.say(name)} ({len(rows)})", *rows[:LINES]]) for name, rows in parts.items())


def start(command: tuple[str, ...], prompt: str) -> subprocess.CompletedProcess[str]:
    """Run the command of the config with the prompt."""
    try:
        return subprocess.run(command, input=prompt, capture_output=True, text=True, timeout=TIMEOUT)
    except (OSError, subprocess.TimeoutExpired) as error:
        raise SourceError(type(error).__name__) from None


def ask(command: tuple[str, ...], prompt: str) -> str:
    """Return the text of the model."""
    result = start(command, prompt)
    text = result.stdout.strip()
    if result.returncode or not text:
        raise SourceError(result.stderr.strip()[:200] or "no text")
    return text


def write(command: tuple[str, ...], period: Period, context: Context, folder: Path) -> bool:
    """Ask for the review of a period and save it."""
    is_open, texts = context.book.is_open(period), context.texts
    state = texts.say("not_complete") if is_open else texts.say("complete")
    prompt = texts.say("review_prompt", period=texts.period(period), state=state, digest=digest(period, context))
    today = context.book.today.isoformat()
    return save(folder, period, Review(period.label, today, not is_open, ask(command, prompt)))


def due(context: Context, folder: Path) -> list[Period]:
    """Return the last quarters and years that need a review."""
    today = context.book.today
    near = [period for kind in KINDS for now in [periods.of_day(kind, today)] for period in (periods.before(now), now)]
    with_work = (period for period in near if context.book.has(period))
    return [period for period in with_work if is_due(load(folder, period), context.book.is_open(period), today)]


def section(review: Review, texts: Texts) -> str:
    """Return a review as a part of a board, with who wrote it and when."""
    state = texts.say("complete" if review.final else "not_complete")
    return (
        f"## {texts.say('review_title')}\n\n_{texts.say('review_note', day=review.day, state=state)}_\n\n{review.text}"
    )


def load_all(folder: Path, texts: Texts) -> dict[str, str]:
    """Return every review as a part of its board."""
    labels = (file.stem for file in sorted((folder / "data/reviews").glob("*.json")))
    found = {label: load(folder, Period("", label, dt.date.min, dt.date.min)) for label in labels}
    return {label: section(review, texts) for label, review in found.items() if review}

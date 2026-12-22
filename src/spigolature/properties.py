"""The properties of the notes of the user. The text of a note never changes."""

import json
import re
from collections import Counter
from collections.abc import Callable, Iterable
from pathlib import Path

from spigolature import periods
from spigolature.boards.parts import Context, short_names
from spigolature.days import Usage
from spigolature.files import write_changed
from spigolature.periods import Period
from spigolature.texts import Texts
from spigolature.totals import Totals

HEAD = re.compile(r"\A---\n(?P<head>.*?)^---[ \t]*$", re.S | re.M)
PLAIN = re.compile(r"[A-Za-z0-9_][\w./#+-]*(?: [\w./#+-]+)*")
MAIN_REPOS = 3
SMALL_SHARE = 0.01


# ---------------------------------------------------------------- YAML


def flow(items: Iterable[str]) -> str:
    """Return a YAML list on one line. A text with a sign that YAML uses is in quotes."""
    return f"[{', '.join(item if PLAIN.fullmatch(item) else json.dumps(item, ensure_ascii=False) for item in items)}]"


def set_property(head: str, name: str, value: str) -> str:
    """Set one property. A list on more lines goes away with its name."""
    line = f"{name}: {value}\n"
    old = re.compile(rf"^{re.escape(name)}:.*\n(?:(?:[ \t]+|- ).*\n)*", re.M)
    return old.sub(lambda _: line, head, count=1) if old.search(head) else head + line


def with_properties(text: str, values: dict[str, str]) -> str:
    """Return a note with some properties."""
    match = HEAD.match(text)
    head, rest = (match["head"], text[match.end() :]) if match else ("", f"\n{text}")
    for name, value in values.items():
        head = set_property(head, name, value)
    return f"---\n{head}---{rest}"


# ---------------------------------------------------------------- values


def describe(totals: Totals, texts: Texts) -> str:
    """Return the work of a period in one line."""
    names = short_names(totals.repos)
    main = [f"{names[repo]} ({texts.count('commits', count)})" for repo, count in totals.repos.most_common(MAIN_REPOS)]
    actions = [(action, len(totals.did(action))) for action in ("opened", "merged", "reviewed")]
    counts = [texts.count(action, count) for action, count in actions if count]
    sentences = [texts.say("work_on", repos=", ".join(main))] if main else []
    return " ".join([*sentences, *([f"{', '.join(counts)}."] if counts else [])]) or texts.say("no_work")


def names_of(accounts: dict[str, str]) -> dict[str, Callable[[Usage], str]]:
    """Return the properties of the AI work, and how to read each one."""
    return {
        "ai_tools": lambda row: row.tool,
        "ai_accounts": lambda row: accounts.get(row.account, row.account),
        "ai_models": lambda row: row.model,
    }


def used(usage: Iterable[Usage], name_of: Callable[[Usage], str]) -> list[str]:
    """Return the names that did a visible part of the AI work, the main one first."""
    messages = Counter(name for row in usage for name in [name_of(row)] * row.messages)
    visible = messages.total() * SMALL_SHARE
    return [name for name, count in messages.most_common() if name and count >= visible]


def shared(totals: Totals, context: Context, remotes: dict[str, str]) -> dict[str, str]:
    """Return the properties that every period has. `remotes` has the local name of the repository of a request."""
    repos = {*totals.repos, *(remotes.get(item.repo.lower(), item.repo) for item in totals.requests)}
    readers = names_of(context.accounts)
    ai = {name: flow(used(totals.usage, name_of)) for name, name_of in readers.items()}
    description = json.dumps(describe(totals, context.texts), ensure_ascii=False)
    return {"description": description, "repos": flow(sorted(repos)), **ai}


def of_a_day(totals: Totals) -> dict[str, str]:
    """Return the properties of a day. A day with no AI usage has no cost."""
    cost = {"ai_cost": f"{totals.cost:.2f}"} if totals.cost else {}
    return {
        "jira": flow(card.key for card in totals.cards),
        "prs": flow(f"{item.repo}#{item.number}" for item in totals.requests),
        "merged": str(len(totals.did("merged"))),
        "reviews": str(len(totals.did("reviewed"))),
        "cards": str(len(totals.cards)),
        **cost,
    }


# ---------------------------------------------------------------- notes


def write_note(path: Path, period: Period, context: Context, remotes: dict[str, str]) -> bool:
    """Write the properties of a note, and tell if it changed."""
    totals = context.book.totals(period)
    values = shared(totals, context, remotes)
    if period.kind == periods.DAILY:
        values |= of_a_day(totals)
    return write_changed(path, with_properties(path.read_text(encoding="utf-8"), values))


def ended_note(period: Period, context: Context) -> Path | None:
    """Return the note of a period that ended, when it exists. The user writes in the notes of the other periods."""
    note = context.links.note(period)
    path = context.links.vault / f"{note}.md"
    is_ready = note and context.book.has(period) and not context.book.is_open(period)
    return path if is_ready and path.exists() else None


def write_notes(found: Iterable[Period], context: Context, remotes: dict[str, str]) -> int:
    """Write the properties of the notes, and count the ones that changed."""
    paths = {period: ended_note(period, context) for period in found}
    return sum(write_note(path, period, context, remotes) for period, path in paths.items() if path)

"""The sessions of omp, from its files in the home folder."""

import re
from bisect import bisect_right
from dataclasses import dataclass, field
from functools import cache
from pathlib import Path

from spigolature.config import Config
from spigolature.days import first_of
from spigolature.live import OpenSession
from spigolature.sources import Answer, Scope, Source, agents, endings
from spigolature.sources.agents import Found, Place, Reply, Tokens

NAME = "omp"
WANTED = re.compile(rb'"type":"(?:session|title|credential_pin|model_usage)"|"role":"assistant"')


@dataclass
class Facts:
    """What a session file says about itself. An account has the time from which the session used it."""

    cwd: str = ""
    title: str = ""
    times: list[str] = field(default_factory=list)
    accounts: list[str] = field(default_factory=list)

    def add(self, record: dict) -> None:
        """Take what a record says. The last folder and the last title are the current ones."""
        if "hash" in record:
            self.add_account(record)
        elif record.get("type") in ("session", "title"):
            self.cwd = record.get("cwd", self.cwd)
            self.title = record.get("title") or self.title

    def add_account(self, record: dict) -> None:
        """Take an Anthropic account and the moment when the session started to use it."""
        if record.get("provider") == "anthropic":
            self.times.append(record.get("timestamp", ""))
            self.accounts.append(record["hash"][: agents.ACCOUNT_LENGTH])

    def account_at(self, time: str) -> str:
        """Return the account at a moment. Before the first one, return the first one."""
        return self.accounts[max(bisect_right(self.times, time) - 1, 0)] if self.accounts else ""


def root() -> Path:
    """Return the folder of the sessions."""
    return Path.home() / ".omp/agent/sessions"


def main_file(path: Path) -> Path:
    """Return the file of the main session. The files of its subagents and advisors are in a folder with its name."""
    folder, session = path.relative_to(root()).parts[:2]
    return root() / folder / f"{session.removesuffix('.jsonl')}.jsonl"


def role(path: Path) -> str:
    """Return who did the work, from the place of the file."""
    if path.name.startswith("__advisor"):
        return "advisor"
    return "main" if path == main_file(path) else "subagent"


@cache
def session_facts(path: Path) -> Facts:
    """Read the folder, the title and the accounts of a session."""
    facts = Facts()
    for record in agents.records(path, WANTED) if path.exists() else ():
        facts.add(record)
    return facts


def account(record: dict, facts: Facts, main: Facts) -> str:
    """Return the account of an answer. Only Anthropic has more than one, so the others have the provider."""
    provider = (record.get("message") or record).get("provider", "")
    time = record.get("timestamp", "")
    return facts.account_at(time) or main.account_at(time) if provider == "anthropic" else provider


def is_answer(record: dict) -> bool:
    """Tell if a record is an answer of a model."""
    return record.get("type") == "model_usage" or (record.get("message") or {}).get("role") == "assistant"


def answers(path: Path) -> Found:
    """Return the answers of a file, with their place. A call of omp itself, such as a title, is a service."""
    main_path = main_file(path)
    facts, main = session_facts(path), session_facts(main_path)
    roles = {"model_usage": "service", "message": role(path)}
    for record in agents.records(path, WANTED):
        if is_answer(record):
            who = roles.get(record["type"], "main")
            yield record, Place(main_path.stem, facts.cwd or main.cwd, who, account(record, facts, main), main.title)


def read(record: dict, place: Place) -> Reply:
    """Return an answer, with the cost that omp writes."""
    body = record.get("message") or record
    usage = body["usage"]
    tokens = Tokens(*(usage.get(name) or 0 for name in ("input", "output", "cacheRead", "cacheWrite")))
    name = body.get("responseId") or f"{place.session}#{record['id']}"
    return Reply(name, record["timestamp"], body["model"], tokens, usage["cost"]["total"], place)


def collect(scope: Scope) -> Answer:
    """Read the sessions that changed. A copy of a session has the same answers, and the first one counts."""
    session_facts.cache_clear()
    found = (item for path in agents.changed_files(root(), scope.start) for item in answers(path))
    replies, unknown = agents.read_replies(found, read)
    return agents.answer(NAME, first_of(replies, lambda reply: reply.id), unknown, scope)


def open_sessions(config: Config) -> list[OpenSession]:
    """Return the last sessions, with how they ended."""
    return endings.open_sessions(NAME, root(), config)


SOURCE = Source(NAME, lambda config: NAME in config.agents, collect, slow=True, live={"sessions": open_sessions})

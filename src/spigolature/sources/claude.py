"""The sessions of Claude Code, from its files in the home folder."""

import re
from pathlib import Path

from spigolature.config import Config
from spigolature.live import OpenSession
from spigolature.sources import Answer, Scope, Source, agents, endings
from spigolature.sources.agents import Found, Place, Reply, Tokens

NAME = "claude"
WANTED = re.compile(rb'"type":"(?:session-owner|custom-title|ai-title)"|"role":"assistant"')


def root() -> Path:
    """Return the folder of the sessions."""
    return Path.home() / ".claude/projects"


def main_file(path: Path) -> Path:
    """Return the file of the main session. A subagent has its file in a folder with the name of the session."""
    folder, session = path.relative_to(root()).parts[:2]
    return root() / folder / f"{session.removesuffix('.jsonl')}.jsonl"


def session_facts(path: Path) -> tuple[str, str]:
    """Return the account and the title of a session. The last record of each one is the current one."""
    account = title = ""
    for record in agents.records(path, WANTED) if path.exists() else ():
        account = record.get("organizationUuid") or account
        title = record.get("customTitle") or record.get("aiTitle") or title
    return account[: agents.ACCOUNT_LENGTH], title


def role(record: dict) -> str:
    """Return who did the work."""
    if str(record.get("entrypoint", "")).startswith("sdk-"):
        return agents.AUTO
    return "subagent" if record.get("isSidechain") else "main"


def answers(path: Path) -> Found:
    """Return the answers of a file, with their place."""
    main = main_file(path)
    account, title = session_facts(main)
    for record in agents.records(path, WANTED):
        if record.get("type") == "assistant" and record["message"].get("model") != "<synthetic>":
            yield record, Place(main.stem, record.get("cwd", ""), role(record), account, title)


def read(record: dict, place: Place) -> Reply:
    """Return an answer. The names of the tokens are the ones of the Anthropic API."""
    message, usage = record["message"], record["message"]["usage"]
    cache = (usage.get("cache_read_input_tokens") or 0, usage.get("cache_creation_input_tokens") or 0)
    tokens = Tokens(usage["input_tokens"], usage["output_tokens"], *cache)
    long_cache = (usage.get("cache_creation") or {}).get("ephemeral_1h_input_tokens") or 0
    return Reply(message["id"], record["timestamp"], message["model"], tokens, None, place, long_cache)


def collect(scope: Scope) -> Answer:
    """Read the sessions that changed. An answer has one record for each of its parts, and the last one is complete."""
    found = (item for path in agents.changed_files(root(), scope.start) for item in answers(path))
    replies, unknown = agents.read_replies(found, read)
    return agents.answer(NAME, list({reply.id: reply for reply in replies}.values()), unknown, scope)


def open_sessions(config: Config) -> list[OpenSession]:
    """Return the last sessions that do not work now."""
    return endings.open_sessions(NAME, root(), config)


SOURCE = Source(NAME, lambda config: NAME in config.agents, collect, slow=True, live={"sessions": open_sessions})

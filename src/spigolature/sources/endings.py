"""How the last sessions of the coding agents ended. It tells which ones wait for the user.

A session file can have hundreds of megabytes, so this reads only its start and its end.
"""

import datetime as dt
import json
import time
from collections.abc import Iterable, Iterator
from pathlib import Path

from spigolature.config import Config
from spigolature.live import FINISHED, NO_ANSWER, QUESTION, SESSION_TIME, STOPPED, OpenSession
from spigolature.sources.agents import project_of

START, END = 200_000, 1_000_000
TITLES = {"title", "session", "ai-title", "custom-title"}
# Claude Code also keeps copies of its requests, which have a message too.
TURNS = {"message", "user", "assistant"}
QUESTIONS = {"ask", "AskUserQuestion", "ExitPlanMode"}
CALLS = {"toolCall", "tool_use"}
STOPS = {"aborted", "error"}
SYNTHETIC = "<synthetic>"
INTERRUPTED = "[Request interrupted"
WORKING = ""


# ---------------------------------------------------------------- files


def last_files(root: Path) -> list[Path]:
    """Return the files of the main sessions that changed in the last days."""
    first = time.time() - SESSION_TIME.total_seconds()
    return sorted(path for path in root.glob("*/*.jsonl") if path.stat().st_mtime >= first)


def both_ends(path: Path) -> list[bytes]:
    """Return the lines at the start and at the end of a file."""
    with path.open("rb") as file:
        size = file.seek(0, 2)
        file.seek(0)
        start = file.read(START) if size > END else b""
        file.seek(max(0, size - END))
        return start.splitlines() + file.read().splitlines()


def read_lines(lines: Iterable[bytes]) -> Iterator[dict]:
    """Return the records of some lines. A line that a limit cut is not a record."""
    for line in lines:
        try:
            record = json.loads(line)
        except ValueError:
            continue
        if isinstance(record, dict):
            yield record


# ---------------------------------------------------------------- the last turn


def is_turn(record: dict) -> bool:
    """Tell if a record is a message of the user, of the agent or of a tool in the main session."""
    if record.get("type") not in TURNS or record.get("isSidechain") or record.get("isMeta"):
        return False
    message = record.get("message")
    return isinstance(message, dict) and message.get("role") in ("user", "assistant", "toolResult")


def blocks(message: dict) -> list[dict]:
    """Return the parts of a message. A plain text is one part."""
    content = message.get("content") or []
    if isinstance(content, str):
        return [{"type": "text", "text": content}]
    return [block for block in content if isinstance(block, dict)]


def is_stopped(message: dict) -> bool:
    """Tell if the user or an error stopped the agent."""
    return message.get("stopReason") in STOPS or message.get("model") == SYNTHETIC


def agent_ending(message: dict) -> str:
    """Return how a message of the agent leaves the session. An open call of a tool is work."""
    if is_stopped(message):
        return STOPPED
    calls = {block.get("name") for block in blocks(message) if block.get("type") in CALLS}
    if not calls:
        return FINISHED
    return QUESTION if calls & QUESTIONS else WORKING


def user_ending(message: dict) -> str:
    """Return how a message of the user leaves the session. The result of a tool is work of the agent."""
    parts = blocks(message)
    if any(block.get("type") == "tool_result" for block in parts):
        return WORKING
    texts = (str(block.get("text", "")) for block in parts)
    return STOPPED if any(text.startswith(INTERRUPTED) for text in texts) else NO_ANSWER


def ending(message: dict) -> str:
    """Return how the last message leaves the session."""
    endings = {"assistant": agent_ending, "user": user_ending}
    return endings[message["role"]](message) if message["role"] in endings else WORKING


# ---------------------------------------------------------------- sessions


def last_value(records: Iterable[dict], *names: str) -> str:
    """Return the last value that some records have for one of the names."""
    values = [record[name] for record in records for name in names if record.get(name)]
    return values[-1] if values else ""


def title_of(records: Iterable[dict]) -> str:
    """Return the title of a session. The last one is the current one."""
    named = (record for record in records if record.get("type") in TITLES)
    return last_value(named, "title", "customTitle", "aiTitle")


def last_turn(records: list[dict]) -> dict | None:
    """Return the last message, or nothing when a program started the session, because it is not of the user."""
    last = next((record for record in reversed(records) if is_turn(record) and "timestamp" in record), None)
    by_program = last and str(last.get("entrypoint", "")).startswith("sdk-")
    return None if by_program else last


def read_session(tool: str, path: Path, config: Config) -> OpenSession | None:
    """Return a session that does not work now, or nothing."""
    records = list(read_lines(both_ends(path)))
    last = last_turn(records)
    how = ending(last["message"]) if last else WORKING
    if how == WORKING:
        return None
    _, project = project_of(last_value(records, "cwd"), config)
    updated = dt.datetime.fromisoformat(last["timestamp"])
    return OpenSession(tool, path.stem, project, title_of(records), how, updated)


def open_sessions(tool: str, root: Path, config: Config) -> list[OpenSession]:
    """Return the last sessions of a tool that do not work now."""
    found = (read_session(tool, path, config) for path in last_files(root))
    return [session for session in found if session]

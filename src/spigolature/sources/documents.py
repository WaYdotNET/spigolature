"""The documents of the vault, such as specs and plans, from the properties at their top."""

import datetime as dt
import re
from collections.abc import Iterator
from pathlib import Path

from spigolature.config import Config, DocumentsConfig
from spigolature.days import Document
from spigolature.sources import Answer, Scope, Source

DATED_NAME = re.compile(r"(\d{4}-\d{2}-\d{2})\b")
HEAD = re.compile(r"\A---\n(.*?)\n---", re.S)


def properties(text: str) -> dict[str, str]:
    """Return the properties of a note that are on one line."""
    head = HEAD.match(text)
    pairs = (line.partition(":") for line in head[1].splitlines()) if head else ()
    return {name: value.partition(" #")[0].strip().strip("\"'") for name, colon, value in pairs if colon}


def note_date(path: Path, found: dict[str, str]) -> dt.date | None:
    """Return the day of a document, from its name or from its `date`."""
    match = DATED_NAME.match(path.name) or DATED_NAME.match(found.get("date", ""))
    try:
        return dt.date.fromisoformat(match[1]) if match else None
    except ValueError:
        return None


def notes_below(folder: Path) -> Iterator[Path]:
    """Return the notes of a folder, without the hidden folders."""
    for path in sorted(folder.rglob("*.md")):
        if not any(part.startswith(".") for part in path.relative_to(folder).parts):
            yield path


def read_document(path: Path, vault: Path, keys: DocumentsConfig) -> tuple[dt.date, Document] | None:
    """Return a document with its day, or None for a note that has no type or no day."""
    found = properties(path.read_text(encoding="utf-8", errors="replace"))
    kind, date = found.get(keys.type_key), note_date(path, found)
    link = path.relative_to(vault).with_suffix("").as_posix()
    return (date, Document(link, kind, found.get(keys.status_key, ""))) if kind and date else None


def read_all(config: Config) -> list[tuple[dt.date, Document]]:
    """Return every document of the vault with its day."""
    paths = (path for folder in config.documents.folders for path in notes_below(folder))
    found = (read_document(path, config.vault, config.documents) for path in paths)
    return [document for document in found if document]


def collect(scope: Scope) -> Answer:
    """Read the documents. This source only reads the vault."""
    return Answer({"documents": read_all(scope.config)})


SOURCE = Source("documents", lambda config: bool(config.documents.folders), collect, always=True, slow=True)

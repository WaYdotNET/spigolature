"""Write the config file. The comments and the other keys of the user stay as they are."""

import json
import re

BARE = re.compile(r"[A-Za-z0-9_-]+")
SECTION = re.compile(r"^\[([^\]]+)\][ \t]*(?:#.*)?$", re.M)


def key(name: str) -> str:
    """Return a key, in quotes when it has a sign that TOML uses."""
    return name if BARE.fullmatch(name) else json.dumps(name)


def value(item: object) -> str:
    """Return a value. A JSON text without its rare signs is also a TOML text."""
    if isinstance(item, dict):
        pairs = ", ".join(f"{key(name)} = {value(part)}" for name, part in item.items())
        return f"{{ {pairs} }}" if pairs else "{}"
    if isinstance(item, list | tuple):
        return f"[{', '.join(map(value, item))}]"
    return json.dumps(item, ensure_ascii=False)


def sections(text: str) -> list[tuple[str, str]]:
    """Split a file in its sections, each one with its name and its text. The keys at the top have an empty name."""
    heads = list(SECTION.finditer(text))
    starts = [0, *(head.start() for head in heads)]
    names = ["", *(head[1].strip() for head in heads)]
    return [(name, text[start:end]) for name, start, end in zip(names, starts, [*starts[1:], len(text)], strict=True)]


def with_line(body: str, name: str, line: str) -> str:
    """Return a section with one key changed, or added at its end."""
    old = re.compile(rf"^{re.escape(name)}[ \t]*=.*$", re.M)
    if old.search(body):
        return old.sub(lambda _: line, body, count=1)
    return f"{body.rstrip()}\n{line}\n\n"


def with_value(text: str, name: str, item: object) -> str:
    """Return the file with one key changed, for example `jira.enabled`."""
    section, _, last = name.rpartition(".")
    parts = sections(text)
    if section not in dict(parts):
        parts.append((section, f"\n[{section}]\n"))
    line = f"{key(last)} = {value(item)}"
    return "".join(with_line(body, key(last), line) if found == section else body for found, body in parts)


def document(values: dict[str, object]) -> str:
    """Return a new file from names such as `jira.enabled`."""
    text = ""
    for name, item in values.items():
        text = with_value(text, name, item)
    return re.sub(r"\n{3,}", "\n\n", text).strip() + "\n"

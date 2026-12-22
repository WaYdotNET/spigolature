"""The parts that the boards share."""

from collections.abc import Iterable, Sequence
from html import escape


def page(parts: Iterable[str]) -> str:
    """Return a board. Each part is its own block, because Obsidian shows an empty area for a tall block."""
    return "\n\n".join(["---\ncssclasses: [spigolature]\n---", *filter(None, parts)]) + "\n"


def header(title: str, facts: str) -> str:
    """Return the title of a board and its small numbers."""
    return f'<div class="spigo"><header><h1>{escape(title)}</h1><p>{escape(facts)}</p></header></div>'


def meter(name: str, hint: str, value: int, top: int) -> str:
    """Return a row with a bar."""
    label = f'<span title="{escape(hint)}">{escape(name)}</span>'
    return f'<div class="row">{label}<i style="width:{value / top:.0%}"></i><b>{value}</b></div>'


def card(title: str, rows: Sequence[str]) -> str:
    """Return a box with a title, or nothing when it has no rows."""
    box = f'<section class="card"><h3>{escape(title)}</h3>{"".join(rows)}</section>'
    return f'<div class="spigo">{box}</div>' if rows else ""


def group(name: str, items: Iterable[str]) -> list[str]:
    """Return the lines of a list with a name. In HTML, Obsidian does not read a text as Markdown."""
    rows = (f"<li>{escape(item, quote=False)}</li>" for item in items)
    return [f"<p><b>{escape(name)}</b></p><ul>", *rows, "</ul>"]


def callout(kind: str, title: str, lines: Sequence[str]) -> str:
    """Return a closed callout, or nothing when it has no lines."""
    return "\n> ".join([f"> [!{kind}]- {title}", *lines]) if lines else ""

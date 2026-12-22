"""The parts that the boards share."""

from collections.abc import Iterable, Sequence
from html import escape


def page(parts: Iterable[str]) -> str:
    """Return a board. Each part is its own block, because Obsidian shows an empty area for a tall block."""
    return "\n\n".join(["---\ncssclasses: [spigolature]\n---", *filter(None, parts)]) + "\n"


def text(value: str) -> str:
    """Return a text that goes between two tags."""
    return escape(value, quote=False)


def link(url: str, name: str) -> str:
    """Return a link to a web page."""
    return f'<a class="external-link" href="{escape(url)}">{text(name)}</a>'


def header(title: str, facts: str, alerts: Iterable[str] = ()) -> str:
    """Return the title of a board, its small numbers and its alerts."""
    lines = "".join(f'<p class="alert">{text(alert)}</p>' for alert in alerts)
    numbers = f"<p>{text(facts)}</p>" if facts else ""
    return f'<div class="spigo"><header><h1>{text(title)}</h1>{numbers}{lines}</header></div>'


def meter(name: str, hint: str, value: int, top: int) -> str:
    """Return a row with a bar."""
    label = f'<span title="{escape(hint)}">{escape(name)}</span>'
    return f'<div class="row">{label}<i style="width:{value / top:.0%}"></i><b>{value}</b></div>'


def item(content: str, note: str) -> str:
    """Return a row with a line of HTML and a small note."""
    return f'<div class="item">{content}<small>{text(note)}</small></div>'


def card(title: str, rows: Sequence[str]) -> str:
    """Return a box with a title, or nothing when it has no rows."""
    return f'<section class="card"><h3>{text(title)}</h3>{"".join(rows)}</section>' if rows else ""


def cards(boxes: Iterable[str]) -> str:
    """Return the boxes side by side, or nothing when all of them are empty."""
    content = "".join(boxes)
    return f'<div class="spigo"><div class="cards">{content}</div></div>' if content else ""


def group(name: str, items: Iterable[str]) -> list[str]:
    """Return the lines of a list of HTML items with a name. In HTML, Obsidian does not read a text as Markdown."""
    return [f"<p><b>{text(name)}</b></p><ul>", *(f"<li>{line}</li>" for line in items), "</ul>"]


def callout(kind: str, title: str, lines: Sequence[str]) -> str:
    """Return a closed callout, or nothing when it has no lines."""
    return "\n> ".join([f"> [!{kind}]- {title}", *lines]) if lines else ""

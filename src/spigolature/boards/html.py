"""The HTML that the boards share. Obsidian shows it with no script and no plugin."""

from collections.abc import Iterable, Sequence
from html import escape


def page(parts: Iterable[str]) -> str:
    """Return a board. Each part is its own block, because Obsidian shows an empty area for a tall block."""
    return "\n\n".join(["---\ncssclasses: [spigolature]\n---", *filter(None, parts)]) + "\n"


def block(content: str) -> str:
    """Return a part of a board, or nothing when it is empty."""
    return f'<div class="spigo">{content}</div>' if content else ""


def text(value: str) -> str:
    """Return a text that goes between two tags."""
    return escape(value, quote=False)


def link(url: str, content: str, css: str = "", hint: str = "") -> str:
    """Return a link to a web page around some HTML."""
    title = f' title="{escape(hint)}"' if hint else ""
    return f'<a class="{f"external-link {css}".strip()}" href="{escape(url)}"{title}>{content}</a>'


def note_link(path: str, content: str, css: str = "", hint: str = "") -> str:
    """Return a link to a note of the vault around some HTML."""
    title = f' title="{escape(hint)}"' if hint else ""
    return f'<a class="{f"internal-link {css}".strip()}" href="{escape(path)}"{title}>{content}</a>'


def item(content: str, note: str) -> str:
    """Return a row with a line of HTML and a small note."""
    return f'<div class="item">{content}<small>{text(note)}</small></div>'


def note(content: str, hint: str = "") -> str:
    """Return a small note. One with a hint stays on one line, because the hint has all of it."""
    title = f' title="{escape(hint)}"' if hint else ""
    return f"<small{title}>{text(content)}</small>"


def wait(content: str, time: str = "", share: float = 0) -> str:
    """Return a row, with a time and its bar when the time is known."""
    bar = f'<b>{text(time)}</b><i style="width:{share:.0%}"></i>' if time else ""
    return f'<div class="wait">{content}{bar}</div>'


def meter(content: str, value: int, top: int) -> str:
    """Return a row with some HTML, a bar and a number."""
    return f'<div class="row">{content}<i style="width:{value / top:.0%}"></i><b>{value}</b></div>'


def paragraph(value: str) -> str:
    """Return a line of text, or nothing when it is empty."""
    return f"<p>{text(value)}</p>" if value else ""


def card(title: str, rows: Sequence[str], css: str = "") -> str:
    """Return a box with a title in HTML, or nothing when it has no rows."""
    name = f"card {css}".strip()
    return f'<section class="{name}"><h3>{title}</h3>{"".join(rows)}</section>' if rows else ""


def titled(title: str, note: str) -> str:
    """Return the title of a box with a small note next to it."""
    return f"{text(title)} <small>{text(note)}</small>"


def grid(items: Iterable[str]) -> str:
    """Return some HTML side by side, or nothing when all of it is empty."""
    content = "".join(items)
    return f'<div class="cards">{content}</div>' if content else ""


def cards(boxes: Iterable[str]) -> str:
    """Return a part of a board with some boxes side by side."""
    return block(grid(boxes))


def group(name: str, items: Iterable[str]) -> list[str]:
    """Return the lines of a list of HTML items with a name. In HTML, Obsidian does not read a text as Markdown."""
    return [f"<p><b>{text(name)}</b></p><ul>", *(f"<li>{line}</li>" for line in items), "</ul>"]


def listing(items: Iterable[str]) -> list[str]:
    """Return the lines of a list of HTML items, or nothing when there are none."""
    lines = [f"<li>{line}</li>" for line in items]
    return ["<ul>", *lines, "</ul>"] if lines else []


def callout(kind: str, title: str, lines: Sequence[str]) -> str:
    """Return a closed callout, or nothing when it is empty.

    Its HTML is on one line. In Live Preview, Obsidian shows the HTML of more lines out of the callout.
    """
    return f"> [!spigo-{kind}]- {title}\n> {''.join(lines)}" if lines else ""

"""The ranking of the AI usage by tokens: the tools, the models and the projects."""

from collections import Counter
from collections.abc import Callable, Sequence
from dataclasses import dataclass

from spigolature.boards import html, parts
from spigolature.boards.parts import Context
from spigolature.days import Usage
from spigolature.groups import place
from spigolature.texts import Texts

FOLDERS = 3


@dataclass(frozen=True)
class Window:
    """The usage of the last days, and the one of the same number of days before."""

    now: Sequence[Usage]
    before: Sequence[Usage]


def tokens_by(usage: Sequence[Usage], name_of: Callable[[Usage], str]) -> Counter[str]:
    """Add the tokens of each name."""
    sums: Counter[str] = Counter()
    for row in usage:
        sums[name_of(row)] += row.tokens
    return sums


def change(now: int, before: int, texts: Texts) -> str:
    """Return how a number changed. A name with no tokens before is new."""
    return texts.change(now / before - 1) if before else texts.say("ranking_new")


def ranking_row(name: str, value: int, share: float, note: str, texts: Texts) -> str:
    """Return a name with its bar, its tokens and its change."""
    label = f'<span title="{html.escape(name)}">{html.text(name)}</span>'
    numbers = f"<b>{html.text(texts.amount(value))}</b><small>{html.text(note)}</small>"
    return f'<div class="row rank">{label}<i style="width:{share:.0%}"></i>{numbers}</div>'


def ranking_rows(window: Window, name_of: Callable[[Usage], str], texts: Texts) -> list[str]:
    """Return the names with more tokens. With no data before, no name has a change."""
    now, before = tokens_by(window.now, name_of), tokens_by(window.before, name_of)
    top = now.most_common(parts.ROWS)
    has_past = before.total() > 0
    return [
        ranking_row(name, value, value / top[0][1], change(value, before[name], texts) if has_past else "", texts)
        for name, value in top
        if value
    ]


# ---------------------------------------------------------------- boxes


def role_bar(usage: Sequence[Usage], texts: Texts) -> str:
    """Return who did the work, without the shares that are too small to see."""
    roles = tokens_by(usage, lambda row: texts.word(f"role_{row.role}", row.role))
    shares = ((name, value / roles.total()) for name, value in roles.most_common())
    return parts.share_bar(texts.say("ranking_roles"), [item for item in shares if item[1] >= parts.SMALL_SHARE])


def tool_box(window: Window, context: Context) -> str:
    """Return the tools, and who did the work in them."""
    texts = context.texts
    rows = ranking_rows(window, lambda row: texts.word(f"source_{row.tool}", row.tool), texts)
    note = f"<small>{html.text(parts.usage_note(window.now, texts))}</small>"
    return html.card(html.text(texts.say("ranking_tools")), [*rows, role_bar(window.now, texts), note])


def model_box(window: Window, context: Context) -> str:
    """Return the models."""
    rows = ranking_rows(window, lambda row: parts.short_model(row.model), context.texts)
    return html.card(html.text(context.texts.say("usage_models")), rows)


def total(usage: Sequence[Usage]) -> int:
    """Return all the tokens of some usage."""
    return sum(row.tokens for row in usage)


def outside_line(usage: Sequence[Usage], context: Context) -> list[str]:
    """Return one line for the folders that are not in a repository, such as the one that has all of them."""
    outside = [row for row in usage if not context.repository_of(place(row))]
    tokens = total(outside)
    names = ", ".join(f"{name}/" for name, _ in tokens_by(outside, place).most_common(FOLDERS))
    share = f"{tokens / total(usage):.0%}"
    line = context.texts.say("ranking_outside", tokens=context.texts.amount(tokens), share=share, folders=names)
    return [html.paragraph(line)] if tokens else []


def project_box(window: Window, context: Context) -> str:
    """Return the repositories, and one line for the work out of them."""
    names = parts.project_names([*window.now, *window.before], context)

    def in_repository(usage: Sequence[Usage]) -> list[Usage]:
        return [row for row in usage if context.repository_of(place(row))]

    inside = Window(in_repository(window.now), in_repository(window.before))
    rows = ranking_rows(inside, lambda row: names[place(row)], context.texts)
    title = html.text(context.texts.say("usage_projects"))
    return html.card(title, [*rows, *outside_line(window.now, context)])


def facts(usage: Sequence[Usage], days: int, texts: Texts) -> str:
    """Return the size of the usage: the tokens, how many come from the cache, and the list price."""
    whole = total(usage)
    cached = f"{sum(row.cache_read for row in usage) / whole:.0%}"
    note = texts.say("ranking_note", tokens=texts.amount(whole), cached=cached, n=days)
    return f"{note} · {texts.say('usage_title', cost=texts.money(parts.total_cost(usage)))}"


def render(window: Window, context: Context, days: int) -> str:
    """Return the ranking, or nothing when the last days have no tokens."""
    if not total(window.now):
        return ""
    title = html.titled(context.texts.say("ranking_title"), facts(window.now, days, context.texts))
    boxes = "".join(box(window, context) for box in (tool_box, model_box, project_box))
    return html.block(f'<h2>{title}</h2><div class="cards">{boxes}</div>')

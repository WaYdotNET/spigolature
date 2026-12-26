"""The boxes that more than one board has."""

from collections import Counter
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field

from spigolature import links, periods
from spigolature.boards import html
from spigolature.days import ESTIMATE, Card, Document, Request, Usage
from spigolature.groups import Groups, place
from spigolature.links import Links
from spigolature.periods import Period
from spigolature.sources.agents import list_prices_date
from spigolature.texts import Texts
from spigolature.totals import Book

ROWS = 5
SMALL_SHARE = 0.01
ACTIONS = ("opened", "merged", "reviewed")


@dataclass(frozen=True)
class Context:
    """What every board needs: the data, the words, the links, the names of the accounts, the reviews and the groups.

    `opens` is the group of the report that the home links, or an empty text for everything. `repository_of` gives the
    repository of a folder, or an empty text for a folder that is not in one.
    """

    book: Book
    texts: Texts
    links: Links
    accounts: dict[str, str]
    reviews: dict[str, str] = field(default_factory=dict)
    groups: Groups = field(default_factory=dict)
    opens: str = ""
    repository_of: Callable[[str], str] = str


# ---------------------------------------------------------------- names


def short_names(repos: Iterable[str]) -> dict[str, str]:
    """Return the last part of each path, or all of it when two repositories have the same last part."""
    names = {repo: repo.rpartition("/")[2] for repo in repos}
    uses = Counter(names.values())
    return {repo: name if uses[name] == 1 else repo for repo, name in names.items()}


def counts(numbers: dict[str, int], texts: Texts) -> str:
    """Return some numbers as one line, without the zeros."""
    return " · ".join(texts.count(name, number) for name, number in numbers.items() if number)


def short_model(name: str) -> str:
    """Return the name of a model without its vendor and its date."""
    name = name.rpartition("/")[2].removeprefix("claude-")
    head, _, tail = name.rpartition("-")
    return head if len(tail) == 8 and tail.isdigit() else name


# ---------------------------------------------------------------- header


def step(period: Period | None, arrow: str, context: Context) -> str:
    """Return the link to the period before or after."""
    if period is None:
        return ""
    return html.note_link(context.links.target(period), arrow, "step", context.texts.period(period))


def tabs(period: Period, context: Context) -> str:
    """Return the links to the home and to the longer periods."""
    home = html.note_link(links.HOME, html.text(context.texts.say("tab_home")))
    longer = (periods.of_day(kind, period.first) for kind in links.around(period))
    names = ((item, html.text(context.texts.say(f"tab_{item.kind}"))) for item in longer)
    others = (html.note_link(context.links.target(item), name) for item, name in names)
    return f"<nav>{home}{''.join(others)}</nav>"


def header(period: Period, facts: str, alerts: Iterable[str], context: Context) -> str:
    """Return the title of a period with its small numbers, its alerts and its links."""
    before, after = (context.book.near(period, side) for side in (-1, 1))
    title = f"{step(before, '‹', context)}<h1>{html.text(context.texts.period(period))}</h1>{step(after, '›', context)}"
    lines = "".join(f'<p class="alert">{html.text(alert)}</p>' for alert in alerts)
    return html.block(f"<header>{title}{html.paragraph(facts)}{tabs(period, context)}{lines}</header>")


# ---------------------------------------------------------------- boxes


def request_row(request: Request, name: str, texts: Texts) -> str:
    """Return the title of a request, with its number and what the user did."""
    did = ", ".join(texts.say(f"did_{action}") for action in ACTIONS if action in request.did)
    return html.item(html.link(request.url, html.text(request.title)), f"{name}#{request.number} · {did}")


def more(number: int, texts: Texts) -> list[str]:
    """Tell how many rows a box hides."""
    return [html.paragraph(texts.say("more", n=number - ROWS))] if number > ROWS else []


def request_rows(requests: Sequence[Request], texts: Texts) -> list[str]:
    """Return the first requests."""
    names = short_names(request.repo for request in requests)
    return [request_row(request, names[request.repo], texts) for request in requests[:ROWS]]


def request_card(title: str, requests: Sequence[Request], texts: Texts) -> str:
    """Return a box with the first requests."""
    rows = request_rows(requests, texts)
    return html.card(f"{html.text(title)} ({len(requests)})", rows + more(len(requests), texts))


def request_list(title: str, requests: Sequence[Request]) -> str:
    """Return a closed list of requests, one group for each repository."""
    names = short_names(request.repo for request in requests)
    lines = []
    for repo, name in names.items():
        mine = (request for request in requests if request.repo == repo)
        lines += html.group(name, (html.link(item.url, html.text(f"#{item.number} {item.title}")) for item in mine))
    return html.callout("requests", f"{title} ({len(requests)})", lines)


def repo_card(repos: Counter[str], texts: Texts, rows: int | None = None) -> str:
    """Return a bar for each repository, the one with more commits first."""
    names = short_names(repos)
    busy = repos.most_common(rows)
    bars = [
        html.meter(f'<span title="{html.escape(repo)}">{html.text(names[repo])}</span>', count, busy[0][1])
        for repo, count in busy
    ]
    return html.card(html.text(texts.say("repos_title")), bars)


def card_line(card: Card) -> str:
    """Return a card in one line. A card that only a text names has no address."""
    if not card.url:
        return html.text(card.key)
    return f"{html.link(card.url, html.text(card.key))} {html.text(card.title)} <small>{html.text(card.status)}</small>"


def card_list(cards: Sequence[Card], texts: Texts) -> str:
    """Return the closed list of the cards."""
    return html.callout("cards", f"{texts.say('cards_title')} ({len(cards)})", html.listing(map(card_line, cards)))


def document_name(document: Document) -> str:
    """Return the name of a document without its date."""
    return document.path.rpartition("/")[2][11:].replace("-", " ") or document.path


def document_link(document: Document) -> str:
    """Return a link to a document."""
    return html.note_link(document.path, html.text(document_name(document)))


def document_line(document: Document) -> str:
    """Return a document in one line, with its type and its status."""
    details = " · ".join(filter(None, (document.type, document.status)))
    return f"{document_link(document)} <small>{html.text(details)}</small>"


def document_list(documents: Sequence[Document], texts: Texts) -> str:
    """Return the closed list of the documents."""
    lines = html.listing(map(document_line, documents))
    return html.callout("documents", f"{texts.say('documents_title')} ({len(documents)})", lines)


# ---------------------------------------------------------------- AI usage


def total_cost(usage: Iterable[Usage]) -> float:
    """Return the list price of some usage."""
    return sum(row.cost for row in usage)


def shares(usage: Sequence[Usage], name_of: Callable[[Usage], str]) -> list[tuple[str, float]]:
    """Return the share of the cost of each name, the largest first, without the ones that are too small to see."""
    whole, costs = total_cost(usage), Counter()
    for row in usage:
        costs[name_of(row)] += row.cost / whole
    return [(name, share) for name, share in costs.most_common() if share >= SMALL_SHARE]


def share_bar(title: str, parts: list[tuple[str, float]], percent: bool = True) -> str:
    """Return one bar with a color for each part, and its legend. `percent` shows the share of each part."""
    colors = [f"c{number % 6 + 1}" for number in range(len(parts))]
    bar = "".join(
        f'<i class="{color}" style="flex-grow:{share:.3f}"></i>'
        for color, (_, share) in zip(colors, parts, strict=True)
    )
    legend = "".join(
        f'<span><i class="{color}"></i>{html.text(f"{name} {share:.0%}" if percent else name)}</span>'
        for color, (name, share) in zip(colors, parts, strict=True)
    )
    return f'{html.paragraph(title)}<div class="bar">{bar}</div><div class="legend">{legend}</div>'


def project_names(usage: Iterable[Usage], context: Context) -> dict[str, str]:
    """Return the name of each folder with some usage: its repository, or the folder itself when it is not in one."""
    repos = {folder: context.repository_of(folder) for folder in {place(row): None for row in usage}}
    names = short_names({repo: None for repo in repos.values() if repo})
    return {folder: names.get(repo) or context.texts.say("folder", name=folder) for folder, repo in repos.items()}


def splits(usage: Sequence[Usage], context: Context) -> dict[str, Callable[[Usage], str]]:
    """Return the ways to split the usage."""
    accounts, unknown = context.accounts, context.texts.say("no_account")
    projects = project_names(usage, context)
    return {
        "projects": lambda row: projects[place(row)],
        "accounts": lambda row: accounts.get(row.account, row.account) or unknown,
        "models": lambda row: short_model(row.model),
    }


def usage_note(usage: Iterable[Usage], texts: Texts) -> str:
    """Tell what the cost is, and if a part of it is an estimate."""
    note = texts.say("usage_note", date=list_prices_date())
    return f"{note} {texts.say('usage_estimate')}" if any(row.role == ESTIMATE for row in usage) else note


def usage_card(usage: Sequence[Usage], context: Context, days: str = "") -> str:
    """Return the cost of the AI usage, split by project, account and model."""
    texts, cost = context.texts, total_cost(usage)
    if not cost:
        return ""
    ways = splits(usage, context).items()
    bars = [share_bar(texts.say(f"usage_{name}"), shares(usage, name_of)) for name, name_of in ways]
    title, note = texts.say("usage_title", cost=texts.money(cost)), usage_note(usage, texts)
    return html.card(html.text(" · ".join(filter(None, (title, days)))), [*bars, f"<small>{html.text(note)}</small>"])

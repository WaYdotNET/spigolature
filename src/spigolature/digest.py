"""The work of a period as text for a model: all the counts, and a fair part of the titles."""

from collections import Counter
from collections.abc import Callable, Iterable, Mapping, Sequence

from spigolature.boards import growth
from spigolature.boards.parts import Context
from spigolature.boards.period import OPEN
from spigolature.days import Card, Document, Request
from spigolature.periods import Period
from spigolature.texts import Texts
from spigolature.totals import Totals

LINES = 150

type Groups = dict[str, list[str]]


# ---------------------------------------------------------------- places


def places(sizes: Mapping[str, int], total: int) -> Counter[str]:
    """Share the places of a list. Each group gets one place in turn, the largest group first."""
    order = sorted(sizes, key=lambda name: (-sizes[name], name))
    turns = sorted((turn, rank) for rank, name in enumerate(order) for turn in range(sizes[name]))
    return Counter(order[rank] for _, rank in turns[:total])


def shared(groups: Groups, total: int = LINES) -> list[str]:
    """Return the first lines of each group, so a long group does not hide the other ones."""
    kept = places({name: len(lines) for name, lines in groups.items()}, total)
    return [line for name, number in kept.items() for line in groups[name][:number]]


def grouped[T](records: Iterable[T], name: Callable[[T], str], line: Callable[[T], str]) -> Groups:
    """Return the line of each record, by group."""
    groups: Groups = {}
    for record in records:
        groups.setdefault(name(record), []).append(line(record))
    return groups


# ---------------------------------------------------------------- text


def counts(key: str, numbers: Mapping[str, int], texts: Texts) -> str:
    """Return how many records each group has, the largest one first."""
    order = sorted(numbers, key=lambda name: (-numbers[name], name))
    return f"{texts.say(key)}: " + ", ".join(f"{name or texts.say('no_status')} {numbers[name]}" for name in order)


def titles(groups: Groups, total: int, texts: Texts) -> list[str]:
    """Return a part of the titles, after a line that tells how many exist."""
    lines = shared(groups)
    return [texts.say("digest_titles", n=len(lines), all=total), *lines]


def project(card: Card) -> str:
    """Return the project of a card."""
    return card.key.rpartition("-")[0]


def card_number(card: Card) -> int:
    """Return the number of a card in its project."""
    return int(card.key.rpartition("-")[2])


# ---------------------------------------------------------------- lists


def commit_lines(repos: Counter[str], texts: Texts) -> list[str]:
    """Return the number of commits of each repository."""
    title = f"{texts.say('commits_title')} ({repos.total()})"
    return [title, counts("digest_repos", repos, texts)] if repos else [title]


def request_lines(requests: Sequence[Request], texts: Texts) -> list[str]:
    """Return the merged requests, the last ones of each repository first."""
    title = f"{texts.say('merged_title')} ({len(requests)})"
    if not requests:
        return [title]
    last_first = sorted(requests, key=lambda item: -item.number)
    groups = grouped(last_first, lambda item: item.repo, lambda item: f"- {item.repo}#{item.number} {item.title}")
    repos = Counter(item.repo for item in requests)
    return [title, counts("digest_repos", repos, texts), *titles(groups, len(requests), texts)]


def card_titles(cards: Iterable[Card]) -> Groups:
    """Return the cards that have a title by project, the last ones first."""
    known = sorted((card for card in cards if card.title), key=lambda card: -card_number(card))
    return grouped(known, project, lambda card: f"- {card.key} {card.title} ({card.status})")


def card_lines(cards: Sequence[Card], texts: Texts) -> list[str]:
    """Return the cards, the last ones of each project first. One with no title is only in the counts."""
    title = f"{texts.say('cards_title')} ({len(cards)})"
    if not cards:
        return [title]
    projects, states = Counter(map(project, cards)), Counter(card.status for card in cards)
    numbers = [counts("digest_projects", projects, texts), counts("digest_states", states, texts)]
    return [title, *numbers, *titles(card_titles(cards), len(cards), texts)]


def document_lines(documents: Sequence[Document], texts: Texts) -> list[str]:
    """Return the open documents, the last ones of each status first. The closed ones are only in the counts."""
    still_open = [item for item in reversed(documents) if item.status in OPEN]
    title = texts.say("open_documents", n=len(still_open), all=len(documents))
    if not documents:
        return [title]
    groups = grouped(still_open, lambda item: item.status, lambda item: f"- {item.type} {item.path} ({item.status})")
    states = Counter(item.status for item in documents)
    return [title, counts("digest_states", states, texts), *titles(groups, len(still_open), texts)]


def records(totals: Totals, texts: Texts) -> list[list[str]]:
    """Return the lines of each kind of work."""
    return [
        commit_lines(totals.repos, texts),
        request_lines(totals.did("merged"), texts),
        card_lines(totals.cards, texts),
        document_lines(totals.documents, texts),
    ]


def write(period: Period, context: Context) -> str:
    """Return the work of a period. A year comes with the numbers of the years before."""
    texts, years = context.texts, [f"- {line}" for line in growth.lines(period, context)]
    before = [[f"{texts.say('growth_title')} ({len(years)})", *years]] if years else []
    return "\n\n".join("\n".join(lines) for lines in before + records(context.book.totals(period), texts))

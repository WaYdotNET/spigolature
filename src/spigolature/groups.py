"""The groups of the user, for example the work and the personal projects."""

from collections.abc import Iterable
from fnmatch import fnmatchcase

from spigolature.days import Card, Commit, Day, Request, Usage, all_cards
from spigolature.totals import Book

type Groups = dict[str, tuple[str, ...]]

NO_GROUP = ""
CARDS = "cards"


def place(record: Commit | Request | Usage) -> str:
    """Return where a record belongs: the repository, or the folder below a root of git."""
    return f"{record.area}/{record.project}".strip("/") if isinstance(record, Usage) else record.repo


def matches(name: str, pattern: str) -> bool:
    """Tell if a pattern has a name, or a folder or an owner above it. The hosts ignore the case, so this does too."""
    name, pattern = name.lower(), pattern.lower()
    return fnmatchcase(name, pattern) or fnmatchcase(name, f"{pattern}/*")


def group_of(name: str, groups: Groups) -> str:
    """Return the first group that has a name."""
    found = (group for group, patterns in groups.items() if any(matches(name, pattern) for pattern in patterns))
    return next(found, NO_GROUP)


def cards_group(card: Card, groups: Groups) -> str:
    """Return the group of a card. It has no repository, so only a pattern such as `cards` or `cards/SHOP` has it."""
    named = {group: tuple(text for text in patterns if text.startswith(CARDS)) for group, patterns in groups.items()}
    return group_of(f"{CARDS}/{card.key.rpartition('-')[0]}", named)


def only(day: Day, group: str, groups: Groups) -> Day:
    """Return the records of a group. A session tells only the name of its project, so it is only in the total."""

    def mine(records: Iterable) -> tuple:
        return tuple(record for record in records if group_of(place(record), groups) == group)

    cards = tuple(card for card in all_cards(day) if group and cards_group(card, groups) == group)
    return Day(day.date, commits=mine(day.commits), requests=mine(day.requests), cards=cards, usage=mine(day.usage))


def split(book: Book, groups: Groups) -> dict[str, Book]:
    """Return the days of each group with some work. The records with no group come last."""
    names = (*groups, NO_GROUP) if groups else ()
    days = {name: {date: only(day, name, groups) for date, day in book.days.items()} for name in names}
    books = {name: Book(found, book.today, book) for name, found in days.items()}
    return {name: part for name, part in books.items() if part.worked}

"""The place of each board, and of the note of the user for the same period."""

import re
from dataclasses import dataclass
from pathlib import Path

from spigolature import periods
from spigolature.periods import Period, quarter_of
from spigolature.texts import Texts

FOLDER = "Spigolature"
HOME = f"{FOLDER}/boards/home"
REPORT = f"{FOLDER}/boards/report"
# The tokens of Obsidian that are numbers, with the same number in Python. `G` and `W` are the ISO week.
NUMBERS = {"YYYY": "%Y", "MM": "%m", "DD": "%d", "GGGG": "%G", "gggg": "%G", "WW": "%V", "ww": "%V"}
TOKENS = re.compile(r"\[([^\]]*)\]|YYYY|GGGG|gggg|MMMM|MMM|MM|dddd|ddd|DD|WW|ww|Q")


def report(name: str = "") -> str:
    """Return the report of a group, or the one of everything."""
    slug = re.sub(r"\W+", "-", name.lower()).strip("-")
    return f"{REPORT}-{slug}" if slug else REPORT


@dataclass(frozen=True)
class NoteName:
    """Where the notes of a period are. The format has the date tokens that Obsidian uses."""

    folder: str
    format: str


def board(period: Period) -> str:
    """Return the board of a period, as a link of Obsidian."""
    return f"{FOLDER}/boards/{period.kind}/{period.label}"


def tokens(period: Period, texts: Texts) -> dict[str, str]:
    """Return the value of each date token for the first day of a period."""
    day = period.first
    month, name = texts.words["months"][day.month - 1], texts.words["weekdays"][day.weekday()]
    names = {"MMMM": month, "MMM": month[:3], "dddd": name, "ddd": name[:3]}
    return {**names, "Q": quarter_of(day).label[-1], **{token: f"{day:{code}}" for token, code in NUMBERS.items()}}


def fill(pattern: str, period: Period, texts: Texts) -> str:
    """Return a format with its values. A text in square brackets stays as it is."""
    values = tokens(period, texts)
    return TOKENS.sub(lambda match: values.get(match[0], match[1]), pattern)


@dataclass(frozen=True)
class Links:
    """Find where a link to a period goes."""

    vault: Path
    notes: dict[str, NoteName]
    texts: Texts

    def note(self, period: Period) -> str | None:
        """Return the note of the user for a period, or None when the config does not have its name."""
        name = self.notes.get(period.kind)
        if name is None:
            return None
        return f"{name.folder}/{fill(name.format, period, self.texts)}".strip("/")

    def target(self, period: Period) -> str:
        """Return the note of the user when it exists, and the board when it does not."""
        note = self.note(period)
        return note if note and (self.vault / f"{note}.md").exists() else board(period)


def around(period: Period) -> list[str]:
    """Return the kinds of the longer periods."""
    return list(periods.KINDS[periods.KINDS.index(period.kind) + 1 :])

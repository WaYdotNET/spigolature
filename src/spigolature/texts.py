"""The words that the user sees, from the language files."""

import tomllib
from collections import ChainMap
from collections.abc import Iterable
from pathlib import Path

from spigolature.errors import UserError
from spigolature.periods import Period

FOLDER = Path(__file__).parent / "text"
DEFAULT = "en"
SIZES = ((10**9, "billions"), (10**6, "millions"), (10**3, "thousands_of"))


class Texts:
    """The words of some languages. A word that the first language does not have comes from the next one."""

    def __init__(self, tables: Iterable[dict]) -> None:
        self.words = ChainMap(*tables)

    def say(self, key: str, **values: object) -> str:
        """Return a text with its values."""
        return self.words[key].format(**values)

    def word(self, key: str, default: str) -> str:
        """Return a text, or another one when no language has it."""
        return self.words.get(key, default)

    def amount(self, value: int) -> str:
        """Return a large number in thousands, millions or billions."""
        size, key = next((item for item in SIZES if value >= item[0]), SIZES[-1])
        number = value / size
        text = f"{number:.1f}" if number < 100 else f"{number:.0f}"
        return self.say(key, n=text.replace(".", self.words["decimal"]))

    def count(self, key: str, number: int) -> str:
        """Return a number with its noun, singular or plural."""
        return self.say(f"{key}_one" if number == 1 else f"{key}_many", n=number)

    def money(self, value: float) -> str:
        """Return a price in dollars."""
        amount = f"{value:,.0f}" if value >= 10 else f"{value:.2f}"
        signs = str.maketrans({",": self.words["thousands"], ".": self.words["decimal"]})
        return self.say("money", amount=amount.translate(signs))

    def change(self, ratio: float) -> str:
        """Return a change: a percentage, or how many times when the value is at least the double."""
        if ratio < 1:
            return f"{ratio:+.0%}".replace("-", "−")
        return f"×{1 + ratio:.1f}".replace(".", self.words["decimal"])

    def duration(self, hours: float) -> str:
        """Return a time in minutes, hours or days."""
        if hours < 1:
            return self.say("minutes", n=round(hours * 60))
        return self.say("hours", n=round(hours)) if hours < 48 else self.say("days", n=round(hours / 24))

    def date_words(self, period: Period) -> dict[str, object]:
        """Return the words of the dates of a period, for its name."""
        first, last, months = period.first, period.last, self.words["months"]
        numbers = {"day": first.day, "last": last.day, "year": period.label[:4], "n": period.label[6:].lstrip("0")}
        names = {"month": months[first.month - 1], "last_month": months[last.month - 1]}
        return {**numbers, **names, "weekday": self.words["weekdays"][first.weekday()]}

    def period(self, period: Period) -> str:
        """Return the name of a period, for a title."""
        name = self.say(f"{period.kind}_name", **self.date_words(period))
        return name[0].upper() + name[1:]

    def short_period(self, period: Period) -> str:
        """Return the short name of a period, for a list."""
        return self.say(f"{period.kind}_short", **self.date_words(period))


def available(folder: Path = FOLDER) -> list[str]:
    """Return the languages that have a file."""
    return sorted(path.stem for path in folder.glob("*.toml"))


def load(languages: Iterable[str], folder: Path = FOLDER) -> Texts:
    """Read the languages in the order of the user."""
    known = available(folder)
    for name in languages:
        if name not in known:
            raise UserError("config_no_language", value=name, known=", ".join(known))
    return Texts(tomllib.loads((folder / f"{name}.toml").read_text(encoding="utf-8")) for name in languages)

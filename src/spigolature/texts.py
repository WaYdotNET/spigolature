"""The words that the user sees, from the language files."""

import datetime as dt
import tomllib
from collections import ChainMap
from collections.abc import Iterable
from pathlib import Path

from spigolature.errors import UserError

FOLDER = Path(__file__).parent / "text"
DEFAULT = "en"


class Texts:
    """The words of some languages. A word that the first language does not have comes from the next one."""

    def __init__(self, tables: Iterable[dict]) -> None:
        self.words = ChainMap(*tables)

    def say(self, key: str, **values: object) -> str:
        """Return a text with its values."""
        return self.words[key].format(**values)

    def count(self, key: str, number: int) -> str:
        """Return a number with its noun, singular or plural."""
        return self.say(f"{key}_one" if number == 1 else f"{key}_many", n=number)

    def day(self, day: dt.date) -> str:
        """Return the long name of a day."""
        weekday, month = self.words["weekdays"][day.weekday()], self.words["months"][day.month - 1]
        name = self.say("day_name", weekday=weekday, day=day.day, month=month, year=day.year)
        return name[0].upper() + name[1:]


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

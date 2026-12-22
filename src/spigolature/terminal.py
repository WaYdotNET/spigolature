"""The questions in the terminal: a list with the space bar, a choice and a text."""

import contextlib
import os
import sys
import termios
import tty
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass

UP, DOWN = ("\x1b[A", "\x1bOA", "k"), ("\x1b[B", "\x1bOB", "j")
SPACE, ENTER, STOP = " ", ("\r", "\n"), ("\x03", "\x1b", "q")
KEY_BYTES = 8


@dataclass
class Option:
    """One line of a list."""

    name: str
    label: str
    note: str = ""
    on: bool = False


class Stopped(Exception):
    """The user closed the question."""


def is_terminal() -> bool:
    """Tell if a person can answer."""
    return sys.stdin.isatty() and sys.stdout.isatty()


@contextlib.contextmanager
def raw_mode() -> Iterator[None]:
    """Read each key when the user presses it."""
    before = termios.tcgetattr(sys.stdin)
    try:
        tty.setcbreak(sys.stdin)
        yield
    finally:
        termios.tcsetattr(sys.stdin, termios.TCSADRAIN, before)


def read_key() -> str:
    """Return one key. An arrow has more than one byte."""
    return os.read(sys.stdin.fileno(), KEY_BYTES).decode("utf-8", errors="ignore")


# ---------------------------------------------------------------- lists


def lines(options: Sequence[Option], place: int, many: bool) -> list[str]:
    """Return the lines of a list. The arrow shows the place of the user."""
    width = max(len(option.label) for option in options)
    found = []
    for number, option in enumerate(options):
        box = f"[{'x' if option.on else ' '}] " if many else ""
        found.append(f"{'>' if number == place else ' '} {box}{option.label:<{width}}  {option.note}".rstrip())
    return found


def draw(shown: Sequence[str], again: bool) -> None:
    """Write the lines, over the old ones when they are there."""
    up = f"\x1b[{len(shown)}A" if again else ""
    sys.stdout.write(up + "".join(f"\r\x1b[K{line}\n" for line in shown))
    sys.stdout.flush()


def moved(place: int, key: str, number: int) -> int:
    """Return the new place after an arrow. The list has no end."""
    return (place + (key in DOWN) - (key in UP)) % number


def press(options: Sequence[Option], place: int, key: str, many: bool) -> int:
    """Do what a key asks for, and return the new place."""
    if key in STOP:
        raise Stopped
    if key == SPACE and many:
        options[place].on = not options[place].on
    return moved(place, key, len(options))


def ask(options: Sequence[Option], many: bool, keys: Callable[[], str]) -> int:
    """Show a list until the user presses Enter, and return the last place."""
    place = 0
    draw(lines(options, place, many), again=False)
    while (key := keys()) not in ENTER:
        place = press(options, place, key, many)
        draw(lines(options, place, many), again=True)
    return place


def choose_many(options: list[Option]) -> list[str]:
    """Return the names that the user turned on."""
    with raw_mode():
        ask(options, True, read_key)
    return [option.name for option in options if option.on]


def choose_one(options: list[Option]) -> str:
    """Return the name that the user selected."""
    with raw_mode():
        return options[ask(options, False, read_key)].name


def text(question: str, default: str = "") -> str:
    """Return a text of the user, or the default."""
    try:
        return input(f"{question}{f' [{default}]' if default else ''}: ").strip() or default
    except EOFError, KeyboardInterrupt:
        raise Stopped from None

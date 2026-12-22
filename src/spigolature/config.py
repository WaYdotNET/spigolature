"""Read and check the config file."""

import tomllib
from dataclasses import dataclass
from pathlib import Path
from zoneinfo import ZoneInfo

from spigolature import texts
from spigolature.errors import UserError

DEFAULT_PATH = Path("~/.config/spigolature/config.toml").expanduser()
TOP = {"vault": str, "languages": list, "timezone": str, "git": dict, "github": dict}
GIT = {"roots": list, "authors": list, "exclude": list}
GITHUB = {"enabled": bool}
EMPTY = ("", [], {})
# The keys that the user can leave out.
DEFAULTS = {"git.exclude": [], "github": {"enabled": False}}


@dataclass(frozen=True)
class GitConfig:
    """What the git source reads."""

    roots: tuple[Path, ...]
    authors: tuple[str, ...]
    exclude: tuple[str, ...]


@dataclass(frozen=True)
class Config:
    """The content of the config file."""

    vault: Path
    languages: tuple[str, ...]
    timezone: ZoneInfo
    git: GitConfig
    github: bool


def read_table(path: Path) -> dict:
    """Read the file as TOML."""
    try:
        return tomllib.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise UserError("config_missing", path=path) from None
    except (tomllib.TOMLDecodeError, UnicodeDecodeError) as error:
        raise UserError("config_not_toml", path=path, error=error) from None


def has_type(value: object, kind: type) -> bool:
    """Tell if a value has the right type. A list has only texts."""
    items = value if isinstance(value, list) else []
    return isinstance(value, kind) and all(isinstance(item, str) and item for item in items)


def check_can_be_empty(name: str) -> None:
    """Stop when the user must give a value."""
    if name not in DEFAULTS:
        raise UserError("config_empty", name=name)


def checked_value(name: str, value: object, kind: type) -> object:
    """Return a value, or stop when its type is wrong or when it is empty."""
    if not has_type(value, kind):
        raise UserError(f"config_not_{kind.__name__}", name=name)
    if value in EMPTY:
        check_can_be_empty(name)
    return value


def check_names(names: set[str], known: set[str]) -> None:
    """Stop at a missing key, and at an unknown one, because it can be a typing mistake."""
    for name in sorted(names - known):
        raise UserError("config_unknown", name=name)
    for name in sorted(known - names - DEFAULTS.keys()):
        raise UserError("config_no_key", name=name)


def checked_table(table: dict, kinds: dict[str, type], prefix: str = "") -> dict:
    """Return a table with the name and the type of every key checked."""
    check_names({prefix + name for name in table}, {prefix + name for name in kinds})
    full = {name: table.get(name, DEFAULTS.get(prefix + name)) for name in kinds}
    return {name: checked_value(prefix + name, full[name], kind) for name, kind in kinds.items()}


def folder(name: str, value: str) -> Path:
    """Return a folder that exists."""
    path = Path(value).expanduser()
    if not path.is_absolute() or not path.is_dir():
        raise UserError("config_no_folder", name=name, path=value)
    return path.resolve()


def zone(value: str) -> ZoneInfo:
    """Return a time zone."""
    try:
        return ZoneInfo(value)
    except (KeyError, ValueError, OSError):  # An unknown zone is a KeyError, a wrong path is one of the others.
        raise UserError("config_no_zone", value=value) from None


def email(value: str) -> str:
    """Return an address of an author."""
    if "@" not in value:
        raise UserError("config_no_email", value=value)
    return value


def git_config(table: dict) -> GitConfig:
    """Check the settings of the git source."""
    values = checked_table(table, GIT, "git.")
    return GitConfig(
        roots=tuple(folder("git.roots", root) for root in values["roots"]),
        authors=tuple(map(email, values["authors"])),
        exclude=tuple(str(Path(pattern).expanduser()) for pattern in values["exclude"]),
    )


def load(path: Path) -> Config:
    """Read the config file. A wrong value stops here, before a scan writes something."""
    table = checked_table(read_table(path), TOP)
    texts.load(table["languages"])
    return Config(
        vault=folder("vault", table["vault"]),
        languages=tuple(table["languages"]),
        timezone=zone(table["timezone"]),
        git=git_config(table["git"]),
        github=checked_table(table["github"], GITHUB, "github.")["enabled"],
    )


def languages_of(path: Path) -> list[str]:
    """Return the known languages of a config file that can be missing or wrong, for the messages about it."""
    try:
        wanted = read_table(path).get("languages")
    except UserError:
        return []
    return [name for name in wanted if name in texts.available()] if isinstance(wanted, list) else []

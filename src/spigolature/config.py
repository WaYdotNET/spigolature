"""Read and check the config file."""

import datetime as dt
import re
import tomllib
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from zoneinfo import ZoneInfo

from spigolature import periods, texts
from spigolature.errors import UserError
from spigolature.groups import Groups
from spigolature.links import NoteName

DEFAULT_PATH = Path("~/.config/spigolature/config.toml").expanduser()
REQUIRED = object()
AGENTS = ("claude", "omp")
BOXES = ("sessions", "reviews", "changes", "cards", "trends", "last_day", "documents", "team", "ai", "year")
ESSENTIAL = ["sessions", "reviews", "changes", "cards", "trends"]
DURATION = re.compile(r"([1-9]\d*)(m|h)")
UNITS = {"m": 60, "h": 3600}
OFF = "off"


class Lists:
    """The type of a table that has a list of texts for each name."""


# Every key of the file, with its type and its value when the user leaves it out.
KEYS: dict[str, tuple[type, object]] = {
    "vault": (str, REQUIRED),
    "languages": (list, REQUIRED),
    "timezone": (str, REQUIRED),
    "git.roots": (list, REQUIRED),
    "git.authors": (list, REQUIRED),
    "git.exclude": (list, []),
    "github.enabled": (bool, False),
    "github.bots_count_as_review": (bool, False),
    "github.approval_checks": (list, []),
    "gitlab.enabled": (bool, False),
    "jira.enabled": (bool, False),
    "jira.site": (str, ""),
    "jira.email": (str, ""),
    "jira.team_project": (str, ""),
    "linear.enabled": (bool, False),
    "linear.team": (str, ""),
    "ai.sources": (list, []),
    "ai.accounts": (dict, {}),
    "groups": (Lists, {}),
    "report.opens": (str, ""),
    "documents.folders": (list, []),
    "documents.type_key": (str, "type"),
    "documents.status_key": (str, "status"),
    "home.boxes": (list, ESSENTIAL),
    "refresh.daily": (str, OFF),
    "refresh.interval": (str, OFF),
    "refresh.hooks": (list, []),
    "refresh.min_age": (str, "10m"),
    "properties": (bool, False),
    "review.enabled": (bool, False),
    "review.command": (list, ["claude", "-p"]),
} | {f"notes.{kind}.{part}": (str, "") for kind in periods.KINDS for part in ("folder", "format")}


@dataclass(frozen=True)
class GitConfig:
    """What the git source reads."""

    roots: tuple[Path, ...]
    authors: tuple[str, ...]
    exclude: tuple[str, ...]


@dataclass(frozen=True)
class JiraConfig:
    """Where the cards of the user are. The token is not in the config."""

    site: str
    email: str
    team_project: str


@dataclass(frozen=True)
class RefreshConfig:
    """What starts a scan. The times are in seconds, and None means off."""

    daily: dt.time | None
    interval: int | None
    hooks: tuple[str, ...]
    min_age: int


@dataclass(frozen=True)
class DocumentsConfig:
    """The folders of the documents, from the vault, and the names of their two properties."""

    folders: tuple[Path, ...]
    type_key: str
    status_key: str


@dataclass(frozen=True)
class Config:
    """The content of the config file. A source that is off is None or empty."""

    vault: Path
    languages: tuple[str, ...]
    timezone: ZoneInfo
    git: GitConfig
    github: bool
    bots_count_as_review: bool
    approval_checks: tuple[str, ...]
    gitlab: bool
    jira: JiraConfig | None
    linear: str | None
    agents: tuple[str, ...]
    accounts: dict[str, str]
    groups: Groups
    opens: str
    documents: DocumentsConfig
    boxes: tuple[str, ...]
    refresh: RefreshConfig
    notes: dict[str, NoteName]
    properties: bool
    review: tuple[str, ...] | None


# ---------------------------------------------------------------- file


def read_table(path: Path) -> dict:
    """Read the file as TOML."""
    try:
        return tomllib.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise UserError("config_missing", path=path) from None
    except (tomllib.TOMLDecodeError, UnicodeDecodeError) as error:
        raise UserError("config_not_toml", path=path, error=error) from None


def flat(table: dict, prefix: str = "") -> Iterator[tuple[str, object]]:
    """Return each key with the name of its section in front."""
    for name, value in table.items():
        full = prefix + name
        is_section = isinstance(value, dict) and full not in KEYS
        yield from flat(value, f"{full}.") if is_section else [(full, value)]


def check_known(name: str) -> None:
    """Stop at an unknown key, because it can be a typing mistake, or a secret that must not be in the file."""
    if name not in KEYS:
        raise UserError("config_secret" if name.endswith("token") else "config_unknown", name=name)


def has_lists(value: object) -> bool:
    """Tell if a value is a table that has a list of texts for each name."""
    return isinstance(value, dict) and all(item and has_type(item, list) for item in value.values())


def has_type(value: object, kind: type) -> bool:
    """Tell if a value has the right type. A list and a table have only texts."""
    if kind is Lists:
        return has_lists(value)
    items = value.values() if isinstance(value, dict) else value if isinstance(value, list) else ()
    return isinstance(value, kind) and all(isinstance(item, str) and item for item in items)


def check_present(name: str, value: object) -> None:
    """Stop when the user must give a value and did not."""
    if value is REQUIRED:
        raise UserError("config_no_key", name=name)
    if value in ("", []):
        raise UserError("config_empty", name=name)


def checked(name: str, values: dict) -> object:
    """Return the value of a key, or stop when it is missing, empty or of the wrong type."""
    kind, default = KEYS[name]
    value = values.get(name, default)
    if default is REQUIRED:
        check_present(name, value)
    if not has_type(value, kind):
        raise UserError(f"config_not_{kind.__name__.lower()}", name=name)
    return value


def read_values(path: Path) -> dict:
    """Return the value of every key."""
    found = dict(flat(read_table(path)))
    for name in found:
        check_known(name)
    return {name: checked(name, found) for name in KEYS}


# ---------------------------------------------------------------- values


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
    except KeyError, ValueError, OSError:  # An unknown zone is a KeyError, a wrong path is one of the others.
        raise UserError("config_no_zone", value=value) from None


def email(name: str, value: str) -> str:
    """Return an email address."""
    if "@" not in value:
        raise UserError("config_no_email", name=name, value=value)
    return value


def choices(name: str, values: list[str], known: tuple[str, ...]) -> tuple[str, ...]:
    """Return some names from a list."""
    for value in values:
        if value not in known:
            raise UserError("config_no_choice", name=name, value=value, known=", ".join(known))
    return tuple(dict.fromkeys(values))


def git_config(values: dict) -> GitConfig:
    """Check the settings of git."""
    return GitConfig(
        roots=tuple(folder("git.roots", root) for root in values["git.roots"]),
        authors=tuple(email("git.authors", author) for author in values["git.authors"]),
        exclude=tuple(str(Path(pattern).expanduser()) for pattern in values["git.exclude"]),
    )


def jira_config(values: dict) -> JiraConfig | None:
    """Check the settings of Jira."""
    if not values["jira.enabled"]:
        return None
    if not values["jira.site"].startswith("https://"):
        raise UserError("config_no_site", name="jira.site")
    login = email("jira.email", values["jira.email"])
    return JiraConfig(values["jira.site"].rstrip("/"), login, values["jira.team_project"])


def duration(name: str, value: str) -> int | None:
    """Return a duration such as `30m` in seconds, or None for `off`."""
    match = DURATION.fullmatch(value)
    if not match and value != OFF:
        raise UserError("config_no_duration", name=name, value=value)
    return int(match[1]) * UNITS[match[2]] if match else None


def clock(name: str, value: str) -> dt.time | None:
    """Return a time of the day, or None for `off`."""
    try:
        return None if value == OFF else dt.datetime.strptime(value, "%H:%M").time()
    except ValueError:
        raise UserError("config_no_time", name=name, value=value) from None


def refresh_config(values: dict) -> RefreshConfig:
    """Check what starts a scan."""
    return RefreshConfig(
        daily=clock("refresh.daily", values["refresh.daily"]),
        interval=duration("refresh.interval", values["refresh.interval"]),
        hooks=choices("refresh.hooks", values["refresh.hooks"], AGENTS),
        min_age=duration("refresh.min_age", values["refresh.min_age"]) or 0,
    )


def note_names(values: dict) -> dict[str, NoteName]:
    """Return the place of the notes of the user, for the periods that have a format."""
    names = {kind: NoteName(values[f"notes.{kind}.folder"], values[f"notes.{kind}.format"]) for kind in periods.KINDS}
    return {kind: name for kind, name in names.items() if name.format}


def documents_config(values: dict, vault: Path) -> DocumentsConfig:
    """Check the settings of the documents."""
    names = values["documents.folders"]
    for name in names:
        folder("documents.folders", str(vault / name))
    # A folder can be a link to another place. The path in the vault is the one that Obsidian knows.
    folders = tuple(vault / name for name in names)
    return DocumentsConfig(folders, values["documents.type_key"], values["documents.status_key"])


def load(path: Path) -> Config:
    """Read the config file. A wrong value stops here, before a scan writes something."""
    values = read_values(path)
    texts.load(values["languages"])
    vault = folder("vault", values["vault"])
    return Config(
        vault=vault,
        languages=tuple(values["languages"]),
        timezone=zone(values["timezone"]),
        git=git_config(values),
        github=values["github.enabled"],
        bots_count_as_review=values["github.bots_count_as_review"],
        approval_checks=tuple(values["github.approval_checks"]),
        gitlab=values["gitlab.enabled"],
        jira=jira_config(values),
        linear=values["linear.team"] if values["linear.enabled"] else None,
        agents=choices("ai.sources", values["ai.sources"], AGENTS),
        accounts=values["ai.accounts"],
        groups={name: tuple(patterns) for name, patterns in values["groups"].items()},
        opens=choices("report.opens", [values["report.opens"]], ("", *values["groups"]))[0],
        documents=documents_config(values, vault),
        boxes=choices("home.boxes", values["home.boxes"], BOXES),
        refresh=refresh_config(values),
        notes=note_names(values),
        properties=values["properties"],
        review=tuple(values["review.command"]) if values["review.enabled"] else None,
    )


def languages_of(path: Path) -> list[str]:
    """Return the known languages of a config file that can be missing or wrong, for the messages about it."""
    try:
        wanted = read_table(path).get("languages")
    except UserError:
        return []
    return [name for name in wanted if name in texts.available()] if isinstance(wanted, list) else []

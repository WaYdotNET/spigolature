"""The commits of the user in the repositories of some folders."""

import datetime as dt
import os
import subprocess
from collections.abc import Iterator, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from fnmatch import fnmatchcase
from pathlib import Path
from zoneinfo import ZoneInfo

from spigolature.config import GitConfig
from spigolature.days import Commit, Day, without_repeats
from spigolature.errors import UserError

FIELD = "\x1f"
TIMEOUT = 120
LOG = (
    "log",
    # The stash and the notes are commits too, but not work of the user.
    "--exclude=refs/stash",
    "--exclude=refs/notes/*",
    "--all",
    "--fixed-strings",
    "--regexp-ignore-case",
    f"--pretty=tformat:%H{FIELD}%at{FIELD}%s",
)


@dataclass(frozen=True)
class Scan:
    """The answer of the git source."""

    days: list[Day]
    repos: int
    failed: list[Path]


def is_excluded(path: Path, patterns: Sequence[str]) -> bool:
    """Tell if a folder matches a pattern of the config."""
    return any(fnmatchcase(str(path), pattern) for pattern in patterns)


def visible(folders: list[str]) -> list[str]:
    """Return the folders without the hidden ones, in a fixed order."""
    return sorted(name for name in folders if not name.startswith("."))


def repos_below(root: Path, exclude: Sequence[str]) -> Iterator[Path]:
    """Find the repositories in a folder. A worktree has a `.git` file, and its commits are in the main checkout."""
    for path, folders, files in root.walk():
        if is_excluded(path, exclude):
            folders.clear()
        elif ".git" in folders:
            yield path
        # The walk goes only in the folders that stay in the list.
        folders[:] = [] if ".git" in [*folders, *files] else visible(folders)


def home_name(path: Path) -> str:
    """Return a path from the home folder, or the full path outside of it."""
    home = Path.home().resolve()
    return path.relative_to(home).as_posix() if path.is_relative_to(home) else path.as_posix()


def root_name(path: Path, root: Path) -> str:
    """Return the path of a repository from its root folder. A root that is a repository has its own name."""
    return root.name if path == root else path.relative_to(root).as_posix()


def find_repos(config: GitConfig) -> dict[str, Path]:
    """Name each repository with its path from the root, or from the home when another root already has that name."""
    roots: dict[Path, Path] = {}
    for root in config.roots:
        for path in repos_below(root, config.exclude):
            roots.setdefault(path, root)
    repos: dict[str, Path] = {}
    for path, root in roots.items():
        name = root_name(path, root)
        repos[home_name(path) if name in repos else name] = path
    return repos


def clean_environment() -> dict[str, str]:
    """Return the environment without the variables that a git hook sets, because they point to its repository."""
    return {name: value for name, value in os.environ.items() if not name.startswith("GIT_")}


def log_command(path: Path, authors: Sequence[str], since: dt.datetime) -> list[str]:
    """Return the git command. The start has a time, because git reads a date alone as the current hour of that day."""
    wanted = [f"--author=<{author}>" for author in authors]
    return ["git", "-C", str(path), "-c", "log.showSignature=false", *LOG, *wanted, f"--since={since.isoformat()}"]


def read_log(command: list[str]) -> list[list[str]] | None:
    """Return the fields of each commit, or None when git fails."""
    try:
        result = subprocess.run(command, capture_output=True, timeout=TIMEOUT, env=clean_environment())
    except FileNotFoundError:
        raise UserError("git_missing") from None
    except subprocess.TimeoutExpired:
        return None
    if result.returncode:
        return None
    # `splitlines` also cuts at characters that a subject can have.
    lines = result.stdout.decode("utf-8", errors="replace").split("\n")
    return [line.split(FIELD, 2) for line in lines if line]


def read_commits(logs: dict[str, list[list[str]] | None], timezone: ZoneInfo) -> list[Commit]:
    """Return the commits of every repository, each one time."""
    rows = [(name, *fields) for name, log in logs.items() for fields in log or ()]
    return without_repeats(
        Commit(name, dt.datetime.fromtimestamp(int(seconds), timezone), sha, subject)
        for name, sha, seconds, subject in rows
    )


def split_days(commits: list[Commit], dates: Sequence[dt.date]) -> list[Day]:
    """Put each commit in its day. A rebase can give a commit of an older day, and it goes away."""
    return [Day(date, tuple(commit for commit in commits if commit.time.date() == date)) for date in dates]


def collect(config: GitConfig, dates: Sequence[dt.date], timezone: ZoneInfo) -> Scan:
    """Read the commits of some days in sequence, from midnight of the first one."""
    repos = find_repos(config)
    since = dt.datetime.combine(dates[0], dt.time(), timezone)
    commands = [log_command(path, config.authors, since) for path in repos.values()]
    with ThreadPoolExecutor() as pool:
        logs = dict(zip(repos, pool.map(read_log, commands), strict=True))
    failed = [repos[name] for name, log in logs.items() if log is None]
    return Scan(split_days(read_commits(logs, timezone), dates), len(repos), failed)

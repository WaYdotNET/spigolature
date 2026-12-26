"""The commits of the user in the repositories of some folders."""

import datetime as dt
import os
import re
import subprocess
from collections.abc import Iterator, Sequence
from concurrent.futures import ThreadPoolExecutor
from fnmatch import fnmatchcase
from pathlib import Path
from zoneinfo import ZoneInfo

from spigolature.config import GitConfig
from spigolature.days import Commit, without_repeats
from spigolature.errors import UserError
from spigolature.sources import Answer, Scope, Source

FIELD = "\x1f"
TIMEOUT = 120
ORIGIN = re.compile(r'\[remote "origin"\][^\[]*?url = \S+?[:/]([^/\s:]+/[^/\s]+?)(?:\.git)?/?\s')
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


def repository_of(name: str, roots: Sequence[Path]) -> str:
    """Return the repository that has a folder below a root, or nothing when none has it.

    A folder that is not there any more keeps its name: it can be a repository that the user deleted.
    """
    root = next((root for root in roots if (root / name).is_dir()), None)
    if root is None:
        return name
    folder = root / name
    above = (path for path in (folder, *folder.parents) if path.is_relative_to(root))
    found = next((path for path in above if (path / ".git").exists()), None)
    return root_name(found, root) if found else ""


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


def remotes(config: GitConfig) -> dict[str, str]:
    """Return the local name of each repository of a code host, from its address: `owner/name`, in lower case."""
    found: dict[str, str] = {}
    for name, path in find_repos(config).items():
        match = ORIGIN.search((path / ".git/config").read_text(encoding="utf-8", errors="replace"))
        if match:
            found.setdefault(match[1].lower(), name)
    return found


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


def collect(scope: Scope) -> Answer:
    """Read the commits. A rebase can also give a commit with an older author time."""
    config = scope.config
    repos = find_repos(config.git)
    commands = [log_command(path, config.git.authors, scope.start) for path in repos.values()]
    with ThreadPoolExecutor() as pool:
        logs = dict(zip(repos, pool.map(read_log, commands), strict=True))
    commits = read_commits(logs, config.timezone)
    warnings = [("git_repo_failed", {"path": repos[name]}) for name, log in logs.items() if log is None]
    return Answer({"commits": [(commit.time.date(), commit) for commit in commits]}, warnings)


SOURCE = Source("git", lambda config: True, collect, always=True)

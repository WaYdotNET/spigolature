"""The board of one day."""

import datetime as dt
from collections import Counter
from itertools import chain
from pathlib import Path

from spigolature.boards import html
from spigolature.days import Day
from spigolature.texts import Texts


def path(folder: Path, day: dt.date) -> Path:
    """Return the file of the board of a day."""
    return folder / "boards/daily" / f"{day.isoformat()}.md"


def short_names(repos: list[str]) -> dict[str, str]:
    """Return the last part of each path, or all of it when two repositories have the same last part."""
    uses = Counter(repo.rpartition("/")[2] for repo in repos)
    return {repo: name if uses[name := repo.rpartition("/")[2]] == 1 else repo for repo in repos}


def facts(day: Day, repos: int, texts: Texts) -> str:
    """Return the small numbers of the header."""
    if not day.commits:
        return texts.say("no_work")
    return f"{texts.count('commits', len(day.commits))} · {texts.count('repos', repos)}"


def commit_lines(day: Day, names: dict[str, str]) -> list[str]:
    """Return the full list of the commits, one group for each repository."""
    groups = (
        html.group(name, (commit.subject for commit in day.commits if commit.repo == repo))
        for repo, name in names.items()
    )
    return list(chain.from_iterable(groups))


def render(day: Day, texts: Texts) -> str:
    """Return the board of a day. It uses only the data of the day file."""
    counts = Counter(commit.repo for commit in day.commits).most_common()
    names = short_names([repo for repo, _ in counts])
    rows = [html.meter(names[repo], repo, count, counts[0][1]) for repo, count in counts]
    title = f"{texts.say('commits_title')} ({len(day.commits)})"
    return html.page([
        html.header(texts.day(day.date), facts(day, len(names), texts)),
        html.card(texts.say("repos_title"), rows),
        html.callout("spigo-commits", title, commit_lines(day, names)),
    ])

"""The board of one day."""

import datetime as dt
from collections import Counter
from itertools import chain
from pathlib import Path

from spigolature.boards import html
from spigolature.days import Day, works
from spigolature.texts import Texts


def path(folder: Path, day: dt.date) -> Path:
    """Return the file of the board of a day."""
    return folder / "boards/daily" / f"{day.isoformat()}.md"


def short_names(repos: list[str]) -> dict[str, str]:
    """Return the last part of each path, or all of it when two repositories have the same last part."""
    uses = Counter(repo.rpartition("/")[2] for repo in repos)
    return {repo: name if uses[name := repo.rpartition("/")[2]] == 1 else repo for repo in repos}


def facts(commits: int, repos: int, texts: Texts) -> str:
    """Return the small numbers of the header."""
    if not commits:
        return texts.say("no_work")
    return f"{texts.count('commits', commits)} · {texts.count('repos', repos)}"


def subject_rows(subjects: Counter[str]) -> list[str]:
    """Return each subject one time, with its number when it is there more than one time."""
    return [f"{subject} ×{number}" if number > 1 else subject for subject, number in subjects.items()]


def repo_rows(repos: list[tuple[str, Counter[str]]], names: dict[str, str]) -> list[str]:
    """Return a bar for each repository. The first one is the longest."""
    return [html.meter(names[repo], repo, len(subjects), len(repos[0][1])) for repo, subjects in repos]


def render(day: Day, texts: Texts) -> str:
    """Return the board of a day. It uses only the data of the day file."""
    repos = sorted(works(day).items(), key=lambda item: -len(item[1]))
    names = short_names([repo for repo, _ in repos])
    commits = sum(len(subjects) for _, subjects in repos)
    groups = (html.group(names[repo], subject_rows(subjects)) for repo, subjects in repos)
    return html.page([
        html.header(texts.day(day.date), facts(commits, len(repos), texts)),
        html.card(texts.say("repos_title"), repo_rows(repos, names)),
        html.callout("spigo-commits", f"{texts.say('commits_title')} ({commits})", list(chain.from_iterable(groups))),
    ])

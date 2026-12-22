"""The board of one day."""

import datetime as dt
from collections import Counter
from collections.abc import Iterable, Sequence
from itertools import chain
from pathlib import Path

from spigolature.boards import html
from spigolature.days import Day, Request, works
from spigolature.texts import Texts

CARD_ROWS = 5
ACTIONS = ("opened", "merged", "reviewed")


def path(folder: Path, day: dt.date) -> Path:
    """Return the file of the board of a day."""
    return folder / "boards/daily" / f"{day.isoformat()}.md"


def short_names(repos: Iterable[str]) -> dict[str, str]:
    """Return the last part of each path, or all of it when two repositories have the same last part."""
    names = {repo: repo.rpartition("/")[2] for repo in repos}
    uses = Counter(names.values())
    return {repo: name if uses[name] == 1 else repo for repo, name in names.items()}


# ---------------------------------------------------------------- commits

def subject_rows(subjects: Counter[str]) -> list[str]:
    """Return each subject one time, with its number when it is there more than one time."""
    return [html.text(f"{subject} ×{number}" if number > 1 else subject) for subject, number in subjects.items()]


def repo_card(repos: dict[str, Counter[str]], texts: Texts) -> str:
    """Return a bar for each repository. The first one is the longest."""
    names = short_names(repos)
    top = max(map(len, repos.values()), default=0)
    rows = [html.meter(names[repo], repo, len(subjects), top) for repo, subjects in repos.items()]
    return html.card(texts.say("repos_title"), rows)


def commit_list(repos: dict[str, Counter[str]], texts: Texts) -> str:
    """Return the full list of the commits, one group for each repository."""
    names = short_names(repos)
    groups = (html.group(names[repo], subject_rows(subjects)) for repo, subjects in repos.items())
    title = f"{texts.say('commits_title')} ({sum(map(len, repos.values()))})"
    return html.callout("spigo-commits", title, list(chain.from_iterable(groups)))


# ---------------------------------------------------------------- change requests

def with_action(requests: Iterable[Request], action: str) -> list[Request]:
    """Return the requests with an action of the user."""
    return [request for request in requests if action in request.did]


def request_row(request: Request, repo: str, texts: Texts) -> str:
    """Return the title of a request, with its number and what the user did."""
    did = ", ".join(texts.say(f"did_{action}") for action in ACTIONS if action in request.did)
    return html.item(html.link(request.url, request.title), f"{repo}#{request.number} · {did}")


def request_card(title: str, requests: Sequence[Request], names: dict[str, str], texts: Texts) -> str:
    """Return a box with the first requests. The closed list has all of them."""
    rows = [request_row(request, names[request.repo], texts) for request in requests[:CARD_ROWS]]
    hidden = len(requests) - len(rows)
    more = [f"<p>{html.text(texts.say('more', n=hidden))}</p>"] if hidden else []
    return html.card(f"{title} ({len(requests)})", rows + more)


def request_cards(day: Day, texts: Texts) -> list[str]:
    """Return the merged requests, then the other ones. A request is in one box only."""
    names = short_names(request.repo for request in day.requests)
    merged = with_action(day.requests, "merged")
    others = [request for request in day.requests if request not in merged]
    return [
        request_card(texts.say("merged_title"), merged, names, texts),
        request_card(texts.say("others_title"), others, names, texts),
    ]


def request_list(day: Day, texts: Texts) -> str:
    """Return the full list of the requests, one group for each repository."""
    names = short_names(request.repo for request in day.requests)
    lines = []
    for repo, name in names.items():
        items = [html.link(request.url, f"#{request.number} {request.title}")
                 for request in day.requests if request.repo == repo]
        lines += html.group(name, items)
    return html.callout("spigo-requests", f"{texts.say('requests_title')} ({len(day.requests)})", lines)


# ---------------------------------------------------------------- page

def facts(day: Day, repos: dict[str, Counter[str]], texts: Texts) -> str:
    """Return the numbers of the header, without the zeros."""
    numbers = {"commits": sum(map(len, repos.values())), "repos": len(repos)}
    numbers |= {action: len(with_action(day.requests, action)) for action in ACTIONS}
    shown = [texts.count(name, number) for name, number in numbers.items() if number]
    nothing = "" if day.failed else texts.say("no_work")
    return " · ".join(shown) or nothing


def render(day: Day, texts: Texts) -> str:
    """Return the board of a day. It uses only the data of the day file."""
    repos = dict(sorted(works(day).items(), key=lambda item: -len(item[1])))
    alerts = [texts.say("data_missing", source=texts.say(f"source_{name}")) for name in day.failed]
    return html.page([
        html.header(texts.day(day.date), facts(day, repos, texts), alerts),
        html.cards([*request_cards(day, texts), repo_card(repos, texts)]),
        request_list(day, texts),
        commit_list(repos, texts),
    ])

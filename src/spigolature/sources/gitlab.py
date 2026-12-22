"""The merge requests that the user opened, merged and approved, from the `glab` command."""

import datetime as dt
import json
import subprocess
from collections import defaultdict
from collections.abc import Iterable, Iterator
from functools import cache
from urllib.parse import urlencode

from spigolature import live
from spigolature.config import Config
from spigolature.days import Request
from spigolature.errors import SourceError
from spigolature.sources import Answer, Scope, Source

TIMEOUT = 120
PAGE = 100
# What GitLab says about a request that cannot merge. The other states wait for somebody.
PROBLEMS = {
    "conflict": live.CONFLICT,
    "need_rebase": live.CONFLICT,
    "requested_changes": live.CHANGES,
    "ci_must_pass": live.CHECKS,
}


def ask(path: str, **query: object) -> list | dict:
    """Return the answer of one address of the GitLab API."""
    command = ["glab", "api", f"{path}?{urlencode(query)}" if query else path]
    try:
        result = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", timeout=TIMEOUT)
    except (OSError, subprocess.TimeoutExpired) as error:
        raise SourceError(str(error)) from None
    if result.returncode:
        raise SourceError(result.stderr.strip().partition("\n")[0])
    return json.loads(result.stdout)


def ask_all(path: str, **query: object) -> Iterator[dict]:
    """Return every item of a list, page after page."""
    page, items = 1, [None] * PAGE
    while len(items) == PAGE:
        items = ask(path, **query, per_page=PAGE, page=page)
        yield from items
        page += 1


# ---------------------------------------------------------------- days


def read_request(item: dict, did: Iterable[str], scope: Scope) -> Request:
    """Return a request from an answer of GitLab. The full reference is for example `team/shop!12`."""
    return Request(
        repo=item["references"]["full"].rpartition("!")[0],
        number=item["iid"],
        title=item["title"],
        url=item["web_url"],
        opened=scope.local(item["created_at"]),
        merged=scope.local(item["merged_at"]) if item.get("merged_at") else None,
        did=tuple(sorted(did)),
    )


def own_requests(scope: Scope) -> Iterator[tuple[dt.date, Request]]:
    """Return each own request on the days of its opening and of its merge."""
    query = {"scope": "created_by_me", "state": "all", "updated_after": scope.start.isoformat()}
    if scope.is_past:
        query["created_before"] = scope.end.isoformat()
    for item in ask_all("merge_requests", **query):
        actions: dict[dt.date, set[str]] = defaultdict(set)
        for action, time in (("opened", item["created_at"]), ("merged", item.get("merged_at"))):
            if time:
                actions[scope.local(time).date()].add(action)
        yield from ((date, read_request(item, did, scope)) for date, did in actions.items())


@cache
def one_request(project: int, number: int) -> dict:
    """Return a request from its project and its number."""
    return ask(f"projects/{project}/merge_requests/{number}")


def approvals(scope: Scope) -> Iterator[tuple[dt.date, Request]]:
    """Return each request that the user approved, on the day of the approval. The API leaves out the two limits."""
    after, before = scope.dates[0] - dt.timedelta(days=1), scope.dates[-1] + dt.timedelta(days=1)
    for event in ask_all("events", action="approved", after=after, before=before):
        item = one_request(event["project_id"], event["target_iid"])
        yield scope.local(event["created_at"]).date(), read_request(item, ["reviewed"], scope)


def collect(scope: Scope) -> Answer:
    """Read the requests that the user opened, merged and approved."""
    return Answer({"requests": [*own_requests(scope), *approvals(scope)]})


# ---------------------------------------------------------------- live


def open_request(item: dict) -> live.OpenRequest:
    """Return an open request. GitLab itself says if a request can merge, with the rules of its project."""
    state = item.get("detailed_merge_status", "")
    return live.OpenRequest(
        repo=item["references"]["full"].rpartition("!")[0],
        number=item["iid"],
        title=item["title"],
        url=item["web_url"],
        author=item["author"]["username"],
        opened=dt.datetime.fromisoformat(item["created_at"]),
        updated=dt.datetime.fromisoformat(item["updated_at"]),
        draft=item.get("draft", False),
        approved=state == "mergeable",
        problem=PROBLEMS.get(state, ""),
    )


def own_open(_config: Config) -> list[live.OpenRequest]:
    """Return the open requests of the user."""
    return [open_request(item) for item in ask_all("merge_requests", scope="created_by_me", state="opened")]


def to_review(_config: Config) -> list[live.OpenRequest]:
    """Return the open requests that have the user as a reviewer."""
    user = ask("user")["username"]
    found = ask_all("merge_requests", scope="all", state="opened", reviewer_username=user)
    return [request for request in map(open_request, found) if not request.draft]


SOURCE = Source("gitlab", lambda config: config.gitlab, collect, live={"open": own_open, "reviews": to_review})

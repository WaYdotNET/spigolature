"""The pull requests that the user opened, merged and reviewed, from the `gh` command."""

import datetime as dt
import json
import subprocess
import time
from collections import defaultdict
from collections.abc import Callable, Iterable, Iterator

from spigolature import live
from spigolature.config import Config
from spigolature.days import Request
from spigolature.errors import SourceError
from spigolature.sources import Answer, Scope, Source

TIMEOUT = 120
FREE_CALLS = 25
PAUSE = 2.1
FIELDS = "number title url createdAt mergedAt repository { nameWithOwner }"
REVIEWS = " reviews(last: 50, author: %s) { nodes { submittedAt } }"
# With more than 25 requests and their reviews, GitHub goes over its resource limit and gives only a part of the data.
SEARCH = """query($search: String!, $after: String) {
  viewer { login }
  search(query: $search, type: ISSUE, first: 25, after: $after) {
    pageInfo { hasNextPage endCursor }
    nodes { ... on PullRequest { %s } }
  }
}"""

type Events = Callable[[dict], Iterator[tuple[str, str | None]]]


def slow_down() -> None:
    """Wait before a request, when there are many. GitHub permits 30 searches in a minute."""
    ask.calls += 1
    if ask.calls > FREE_CALLS:
        time.sleep(PAUSE)


def ask(search: str, fields: str, after: str | None) -> dict:
    """Return one page of a search. A partial answer also has an exit code, and it is a failure."""
    page = ["-f", f"after={after}"] if after else []
    slow_down()
    command = ["gh", "api", "graphql", "-f", f"query={SEARCH % fields}", "-f", f"search={search}", *page]
    try:
        result = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", timeout=TIMEOUT)
    except (OSError, subprocess.TimeoutExpired) as error:
        raise SourceError(str(error)) from None
    if result.returncode:
        raise SourceError(result.stderr.strip().partition("\n")[0])
    return json.loads(result.stdout)["data"]


ask.calls = 0


def pages(search: str, fields: str) -> Iterator[dict]:
    """Return every page of a search."""
    after, more = None, True
    while more:
        data = ask(search, fields, after)
        yield data
        info = data["search"]["pageInfo"]
        after, more = info["endCursor"], info["hasNextPage"]


def own_events(node: dict) -> Iterator[tuple[str, str | None]]:
    """Return what the user did with an own request."""
    yield "opened", node["createdAt"]
    yield "merged", node["mergedAt"]


def review_events(node: dict) -> Iterator[tuple[str, str | None]]:
    """Return the reviews of the user. A review that the user did not send has no time."""
    for review in node["reviews"]["nodes"]:
        yield "reviewed", review["submittedAt"]


def by_day(node: dict, events: Events, scope: Scope) -> Iterator[tuple[dt.date, Request]]:
    """Return a request one time for each day with an action of the user."""
    actions: dict[dt.date, set[str]] = defaultdict(set)
    for action, moment in events(node):
        if moment:
            actions[scope.local(moment).date()].add(action)
    for date, did in actions.items():
        yield date, read_request(node, did, scope)


def read_request(node: dict, did: set[str], scope: Scope) -> Request:
    """Return a request from an answer of GitHub."""
    return Request(
        repo=node["repository"]["nameWithOwner"],
        number=node["number"],
        title=node["title"],
        url=node["url"],
        opened=scope.local(node["createdAt"]),
        merged=scope.local(node["mergedAt"]) if node["mergedAt"] else None,
        did=tuple(sorted(did)),
    )


def read_pages(answers: Iterable[dict], events: Events, scope: Scope) -> Iterator[tuple[dt.date, Request]]:
    """Return the requests of some pages, one time for each day."""
    for data in answers:
        for node in data["search"]["nodes"]:
            yield from by_day(node, events, scope)


def searches(scope: Scope) -> tuple[list[str], list[str]]:
    """Return the searches of the own requests and of the reviewed ones.

    An action always changes the time of its request, so one search is enough for the last days. For the past, the
    search takes the requests that were open in those days, because the time of the last change is of no use.
    """
    start, end = scope.start.isoformat(), (scope.end - dt.timedelta(seconds=1)).isoformat()
    reviewed = "is:pr reviewed-by:@me -author:@me"
    if not scope.is_past:
        return [f"is:pr author:@me updated:>={start}"], [f"{reviewed} updated:>={start}"]
    own = [f"is:pr author:@me {action}:{start}..{end}" for action in ("created", "merged")]
    return own, [f"{reviewed} created:<={end} {state}" for state in (f"closed:>={start}", "is:open")]


def collect(scope: Scope) -> Answer:
    """Read the requests that the user opened, merged and reviewed."""
    own_searches, review_searches = searches(scope)
    own = [page for search in own_searches for page in pages(search, FIELDS)]
    # The filter of the reviews needs the name of the user, which comes with each answer.
    fields = FIELDS + REVIEWS % json.dumps(own[0]["viewer"]["login"])
    reviewed = (page for search in review_searches for page in pages(search, fields))
    found = [*read_pages(own, own_events, scope), *read_pages(reviewed, review_events, scope)]
    return Answer({"requests": found})


# ---------------------------------------------------------------- live

OPEN_FIELDS = "number title url isDraft createdAt updatedAt author { login } repository { nameWithOwner }"
STATE_FIELDS = (
    " mergeable latestOpinionatedReviews(first: 10) { nodes { state author { __typename } } }"
    " commits(last: 1) { nodes { commit { statusCheckRollup { state } } } }"
)
RED = ("FAILURE", "ERROR")
RUNNING = ("PENDING", "EXPECTED")


def checks(node: dict) -> str:
    """Return the state of the checks, or an empty text for a request with no checks."""
    return (node["commits"]["nodes"][0]["commit"]["statusCheckRollup"] or {}).get("state", "")


def problem(node: dict) -> str:
    """Return why a request cannot merge, or an empty text."""
    if node["mergeable"] == "CONFLICTING":
        return live.CONFLICT
    if any(review["state"] == "CHANGES_REQUESTED" for review in node["latestOpinionatedReviews"]["nodes"]):
        return live.CHANGES
    return live.CHECKS if checks(node) in RED else ""


def is_approved(node: dict, bots_count: bool) -> bool:
    """Tell if somebody approved a request. GitHub gives no decision for a repository with no required review."""
    approvals = [
        review["author"] or {} for review in node["latestOpinionatedReviews"]["nodes"] if review["state"] == "APPROVED"
    ]
    return any(bots_count or author.get("__typename") == "User" for author in approvals)


def open_request(node: dict, **state: object) -> live.OpenRequest:
    """Return an open request from an answer of GitHub."""
    return live.OpenRequest(
        repo=node["repository"]["nameWithOwner"],
        number=node["number"],
        title=node["title"],
        url=node["url"],
        author=(node["author"] or {}).get("login", ""),
        opened=dt.datetime.fromisoformat(node["createdAt"]),
        updated=dt.datetime.fromisoformat(node["updatedAt"]),
        draft=node["isDraft"],
        **state,
    )


def find_open(search: str, fields: str = OPEN_FIELDS) -> list[dict]:
    """Return the open requests of a search."""
    found = pages(f"is:pr is:open archived:false {search}", fields)
    return [node for page in found for node in page["search"]["nodes"]]


def own_open(config: Config) -> list[live.OpenRequest]:
    """Return the open requests of the user, with what stops them."""
    return [
        open_request(
            node,
            approved=is_approved(node, config.bots_count_as_review),
            problem=problem(node),
            checks_run=checks(node) in RUNNING,
        )
        for node in find_open("author:@me", OPEN_FIELDS + STATE_FIELDS)
    ]


def to_review(_config: Config) -> list[live.OpenRequest]:
    """Return the requests that wait for a review of the user, or of a team of the user."""
    direct = {node["url"] for node in find_open("draft:false user-review-requested:@me")}
    every = find_open("draft:false review-requested:@me")
    return [open_request(node, for_team=node["url"] not in direct) for node in every]


SOURCE = Source("github", lambda config: config.github, collect, live={"open": own_open, "reviews": to_review})

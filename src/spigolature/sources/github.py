"""The pull requests that the user opened, merged and reviewed, from the `gh` command."""

import datetime as dt
import json
import subprocess
import time
from collections import defaultdict
from collections.abc import Callable, Iterable, Iterator
from dataclasses import replace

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
OWN_FIELDS = (
    f"{FIELDS} reviews(first: 30) {{ nodes {{ submittedAt viewerDidAuthor author {{ __typename }} }} }}"
    " timelineItems(first: 20, itemTypes: [READY_FOR_REVIEW_EVENT]) { nodes {"
    " ... on ReadyForReviewEvent { createdAt } } }"
)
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


def is_counted(review: dict, bots_count: bool) -> bool:
    """Tell if a review is of a person, or of a bot that counts. The author of a deleted account has no data."""
    return bots_count or (review["author"] or {}).get("__typename") == "User"


# The times of GitHub are all in UTC and in the same format, so their text has their order.
def first_review(node: dict, bots_count: bool) -> str:
    """Return the time of the first review of another person, or an empty text when the merge did not wait for one."""
    others = (review for review in node["reviews"]["nodes"] if not review["viewerDidAuthor"])
    times = (review["submittedAt"] for review in others if is_counted(review, bots_count))
    first = min(filter(None, times), default="")
    return "" if node["mergedAt"] and first > node["mergedAt"] else first


def review_times(node: dict, scope: Scope) -> dict[str, dt.datetime]:
    """Return the two ends of the wait for the first review: the end of the draft or the opening, and the review."""
    first = first_review(node, scope.config.bots_count_as_review)
    if not first:
        return {}
    ends = (event["createdAt"] for event in node["timelineItems"]["nodes"])
    ready = max((end for end in ends if end <= first), default=node["createdAt"])
    return {"ready": scope.local(ready), "first_review": scope.local(first)}


def nodes_of(answers: Iterable[dict]) -> Iterator[dict]:
    """Return the requests of some pages."""
    return (node for data in answers for node in data["search"]["nodes"])


def own_requests(answers: Iterable[dict], scope: Scope) -> Iterator[tuple[dt.date, Request]]:
    """Return the own requests of some pages, one time for each day."""
    for node in nodes_of(answers):
        times = review_times(node, scope)
        yield from ((date, replace(request, **times)) for date, request in by_day(node, own_events, scope))


def reviewed_requests(answers: Iterable[dict], scope: Scope) -> Iterator[tuple[dt.date, Request]]:
    """Return the requests of others in some pages, one time for each day with a review of the user."""
    for node in nodes_of(answers):
        yield from by_day(node, review_events, scope)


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
    own = [page for search in own_searches for page in pages(search, OWN_FIELDS)]
    # The filter of the reviews needs the name of the user, which comes with each answer.
    fields = FIELDS + REVIEWS % json.dumps(own[0]["viewer"]["login"])
    reviewed = (page for search in review_searches for page in pages(search, fields))
    found = [*own_requests(own, scope), *reviewed_requests(reviewed, scope)]
    return Answer({"requests": found})


# ---------------------------------------------------------------- live

OPEN_FIELDS = "number title url isDraft createdAt updatedAt author { login } repository { nameWithOwner }"
STATE_FIELDS = (
    " mergeable latestOpinionatedReviews(first: 10) { nodes { state submittedAt author { __typename } } }"
    " timelineItems(last: 20, itemTypes: [READY_FOR_REVIEW_EVENT, REVIEW_REQUESTED_EVENT]) { nodes {"
    " ... on ReadyForReviewEvent { createdAt } ... on ReviewRequestedEvent { createdAt } } }"
    " commits(last: 1) { nodes { commit { statusCheckRollup { state contexts(first: 100) {"
    " pageInfo { hasNextPage } nodes {"
    " ... on CheckRun { conclusion completedAt } ... on StatusContext { state createdAt } } } } } } }"
)
ASKED_FIELDS = (
    " timelineItems(last: 20, itemTypes: [REVIEW_REQUESTED_EVENT]) { nodes {"
    " ... on ReviewRequestedEvent { createdAt requestedReviewer { ... on User { isViewer } } } } }"
)
RED = ("FAILURE", "ERROR")
# A check of GitHub Actions has more ways to be red than the state of all the checks.
RED_CHECKS = (*RED, "TIMED_OUT", "CANCELLED", "ACTION_REQUIRED", "STARTUP_FAILURE")
RUNNING = ("PENDING", "EXPECTED")


def rollup(node: dict) -> dict:
    """Return the checks of the last commit, or nothing for a request with no checks."""
    return node["commits"]["nodes"][0]["commit"]["statusCheckRollup"] or {}


def checks(node: dict) -> str:
    """Return the state of the checks, or an empty text for a request with no checks."""
    return rollup(node).get("state", "")


def problem(node: dict) -> str:
    """Return why a request cannot merge, or an empty text."""
    if node["mergeable"] == "CONFLICTING":
        return live.CONFLICT
    if any(review["state"] == "CHANGES_REQUESTED" for review in node["latestOpinionatedReviews"]["nodes"]):
        return live.CHANGES
    return live.CHECKS if checks(node) in RED else ""


def approvals(node: dict, bots_count: bool) -> list[str]:
    """Return the times of the approvals. GitHub gives no decision for a repository with no required review."""
    return [
        review["submittedAt"]
        for review in node["latestOpinionatedReviews"]["nodes"]
        if review["state"] == "APPROVED" and is_counted(review, bots_count)
    ]


def refused_at(node: dict) -> str:
    """Return the time of the last review that asks for changes."""
    reviews = node["latestOpinionatedReviews"]["nodes"]
    return max(review["submittedAt"] for review in reviews if review["state"] == "CHANGES_REQUESTED")


def red_at(node: dict) -> str:
    """Return the time of the first red check, or an empty text when no check has it, or when some are not here."""
    contexts = rollup(node)["contexts"]
    if contexts["pageInfo"]["hasNextPage"]:
        return ""
    red = (check for check in contexts["nodes"] if (check.get("conclusion") or check.get("state")) in RED_CHECKS)
    return min(filter(None, (check.get("completedAt") or check.get("createdAt") for check in red)), default="")


def asked_at(node: dict) -> str:
    """Return the last time that somebody asked for a review or ended the draft, or else the opening."""
    return max((event["createdAt"] for event in node["timelineItems"]["nodes"]), default=node["createdAt"])


# GitHub does not tell when a conflict started.
PROBLEM_STARTS = {live.CONFLICT: lambda _node: "", live.CHANGES: refused_at, live.CHECKS: red_at}


def wait_start(node: dict, bots_count: bool) -> str:
    """Return when an own request started to wait for its next step, or an empty text when GitHub does not tell it."""
    if reason := problem(node):
        return PROBLEM_STARTS[reason](node)
    approved = approvals(node, bots_count)
    if not approved:
        return asked_at(node)
    return "" if checks(node) in RUNNING else max(approved)


def user_asked_at(node: dict) -> str:
    """Return the last time that somebody asked the user for a review. The reviewer of a request can be a team."""
    events = node["timelineItems"]["nodes"]
    return max(
        (event["createdAt"] for event in events if (event["requestedReviewer"] or {}).get("isViewer")), default=""
    )


def open_request(node: dict, since: str, **state: object) -> live.OpenRequest:
    """Return an open request from an answer of GitHub, with the start of its wait."""
    return live.OpenRequest(
        repo=node["repository"]["nameWithOwner"],
        number=node["number"],
        title=node["title"],
        url=node["url"],
        author=(node["author"] or {}).get("login", ""),
        opened=dt.datetime.fromisoformat(node["createdAt"]),
        updated=dt.datetime.fromisoformat(node["updatedAt"]),
        draft=node["isDraft"],
        since=dt.datetime.fromisoformat(since) if since else None,
        **state,
    )


def find_open(search: str, fields: str = OPEN_FIELDS) -> list[dict]:
    """Return the open requests of a search."""
    found = pages(f"is:pr is:open archived:false {search}", fields)
    return [node for page in found for node in page["search"]["nodes"]]


def own_open(config: Config) -> list[live.OpenRequest]:
    """Return the open requests of the user, with what stops them."""
    bots_count = config.bots_count_as_review
    return [
        open_request(
            node,
            wait_start(node, bots_count),
            approved=bool(approvals(node, bots_count)),
            problem=problem(node),
            checks_run=checks(node) in RUNNING,
        )
        for node in find_open("author:@me", OPEN_FIELDS + STATE_FIELDS)
    ]


def to_review(_config: Config) -> list[live.OpenRequest]:
    """Return the requests that wait for a review of the user, or of a team of the user."""
    found = find_open("draft:false user-review-requested:@me", OPEN_FIELDS + ASKED_FIELDS)
    direct = {node["url"]: user_asked_at(node) for node in found}
    every = find_open("draft:false review-requested:@me")
    return [open_request(node, direct.get(node["url"], ""), for_team=node["url"] not in direct) for node in every]


SOURCE = Source(
    "github", lambda config: config.github, collect, live={"open": own_open, "reviews": to_review}, version=2
)

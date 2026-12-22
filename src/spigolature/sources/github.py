"""The pull requests that the user opened, merged and reviewed, from the `gh` command."""

import datetime as dt
import json
import subprocess
from collections import defaultdict
from collections.abc import Callable, Iterable, Iterator
from zoneinfo import ZoneInfo

from spigolature.days import Request
from spigolature.errors import SourceError

NAME = "github"
TIMEOUT = 120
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


def ask(search: str, fields: str, after: str | None) -> dict:
    """Return one page of a search. A partial answer also has an exit code, and it is a failure."""
    page = ["-f", f"after={after}"] if after else []
    command = ["gh", "api", "graphql", "-f", f"query={SEARCH % fields}", "-f", f"search={search}", *page]
    try:
        result = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", timeout=TIMEOUT)
    except (OSError, subprocess.TimeoutExpired) as error:
        raise SourceError(str(error)) from None
    if result.returncode:
        raise SourceError(result.stderr.strip().partition("\n")[0])
    return json.loads(result.stdout)["data"]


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


def local(time: str | None, timezone: ZoneInfo) -> dt.datetime | None:
    """Return a time of GitHub in the time zone of the user."""
    return dt.datetime.fromisoformat(time).astimezone(timezone) if time else None


def by_day(node: dict, events: Events, timezone: ZoneInfo) -> Iterator[tuple[dt.date, Request]]:
    """Return a request one time for each day with an action of the user."""
    actions: dict[dt.date, set[str]] = defaultdict(set)
    for action, time in events(node):
        if time:
            actions[local(time, timezone).date()].add(action)
    for date, did in actions.items():
        yield date, read_request(node, did, timezone)


def read_request(node: dict, did: set[str], timezone: ZoneInfo) -> Request:
    """Return a request from an answer of GitHub."""
    return Request(
        repo=node["repository"]["nameWithOwner"],
        number=node["number"],
        title=node["title"],
        url=node["url"],
        opened=local(node["createdAt"], timezone),
        merged=local(node["mergedAt"], timezone),
        did=tuple(sorted(did)),
    )


def read_pages(answers: Iterable[dict], events: Events, timezone: ZoneInfo) -> Iterator[tuple[dt.date, Request]]:
    """Return the requests of some pages, one time for each day."""
    for data in answers:
        for node in data["search"]["nodes"]:
            yield from by_day(node, events, timezone)


def collect(since: dt.datetime, timezone: ZoneInfo) -> list[tuple[dt.date, Request]]:
    """Read the requests that changed from a moment. An action always changes the time of its request."""
    changed = f"is:pr updated:>={since.isoformat()}"
    own = list(pages(f"{changed} author:@me", FIELDS))
    # The filter of the reviews needs the name of the user, which comes with each answer.
    fields = FIELDS + REVIEWS % json.dumps(own[0]["viewer"]["login"])
    reviewed = pages(f"{changed} reviewed-by:@me -author:@me", fields)
    return [*read_pages(own, own_events, timezone), *read_pages(reviewed, review_events, timezone)]

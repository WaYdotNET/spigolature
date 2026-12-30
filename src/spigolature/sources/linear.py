"""The Linear issues of the user, and the ones that the other sources name."""

import datetime as dt
from collections import defaultdict
from collections.abc import Iterator

from spigolature import http, secrets
from spigolature.config import Config
from spigolature.days import Card, Day, named_keys
from spigolature.errors import SourceError
from spigolature.live import OpenCard
from spigolature.sources import Answer, Scope, Source

URL = "https://api.linear.app/graphql"
QUERY = """query($filter: IssueFilter, $after: String) {
  issues(filter: $filter, first: 100, after: $after) {
    pageInfo { hasNextPage endCursor }
    nodes {
      identifier title url createdAt startedAt completedAt updatedAt
      state { name } assignee { displayName }
    }
  }
}"""
TIMES = ("createdAt", "startedAt", "completedAt")
MINE = {"assignee": {"isMe": {"eq": True}}}
STARTED = {"state": {"type": {"eq": "started"}}}


def ask(variables: dict, token: str) -> dict:
    """Return one page of issues. Linear gives an error of a query in a good answer."""
    answer = http.post(URL, {"query": QUERY, "variables": variables}, {"Authorization": token})
    if answer.get("errors"):
        raise SourceError(answer["errors"][0].get("message", "error"))
    return answer["data"]["issues"]


def search(wanted: dict) -> Iterator[dict]:
    """Return every issue of a filter."""
    token, after, more = secrets.read("linear"), None, True
    while more:
        page = ask({"filter": wanted, "after": after}, token)
        yield from page["nodes"]
        after, more = page["pageInfo"]["endCursor"], page["pageInfo"]["hasNextPage"]


def card(issue: dict) -> Card:
    """Return a card from an answer of Linear."""
    return Card(issue["identifier"], issue["title"], issue["state"]["name"], issue["url"])


def moved_cards(scope: Scope) -> Iterator[tuple[dt.date, Card]]:
    """Return each issue of the user on the days when somebody created, started or completed it."""
    limits = {"gte": scope.start.isoformat(), "lt": scope.end.isoformat()}
    for issue in search({**MINE, "or": [{name: limits} for name in TIMES]}):
        days = {scope.local(issue[name]).date() for name in TIMES if issue[name]}
        yield from ((day, card(issue)) for day in sorted(days))


def key_filter(keys: set[str]) -> dict:
    """Return the filter for some keys, such as `ENG-12`."""
    numbers: dict[str, list[int]] = defaultdict(list)
    for key in sorted(keys):
        team, _, number = key.partition("-")
        numbers[team].append(int(number))
    return {"or": [{"team": {"key": {"eq": team}}, "number": {"in": found}} for team, found in numbers.items()]}


def named_cards(days: list[Day]) -> list[tuple[dt.date, Card]]:
    """Return the issues that the texts of the other sources name."""
    named = [(day.date, key) for day in days for key in named_keys(day)]
    if not named:
        return []
    known = {issue["identifier"]: card(issue) for issue in search(key_filter({key for _, key in named}))}
    return [(date, known[key]) for date, key in named if key in known]


def collect(scope: Scope) -> Answer:
    """Read the issues of the days."""
    return Answer({"cards": [*moved_cards(scope), *named_cards(scope.days)]})


# ---------------------------------------------------------------- live


def open_cards(wanted: dict) -> list[OpenCard]:
    """Return the issues in progress of a filter."""
    return [
        OpenCard(
            *vars(card(issue)).values(),
            person=(issue["assignee"] or {}).get("displayName", ""),
            updated=dt.datetime.fromisoformat(issue["updatedAt"]),
            started=dt.datetime.fromisoformat(issue["startedAt"]) if issue["startedAt"] else None,
        )
        for issue in search({**wanted, **STARTED})
    ]


def own_cards(_config: Config) -> list[OpenCard]:
    """Return the issues in progress of the user."""
    return open_cards(MINE)


def team_cards(config: Config) -> list[OpenCard]:
    """Return the issues in progress of the team, or nothing when the config has no team."""
    return open_cards({"team": {"key": {"eq": config.linear}}}) if config.linear else []


SOURCE = Source(
    "linear", lambda config: config.linear is not None, collect, live={"cards": own_cards, "team": team_cards}
)

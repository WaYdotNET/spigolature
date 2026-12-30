"""The Jira cards of the user, and the ones that the other sources name."""

import base64
import datetime as dt
from collections.abc import Iterator

from spigolature import http, secrets
from spigolature.config import Config, JiraConfig
from spigolature.days import Card, Day, named_keys
from spigolature.live import OpenCard
from spigolature.sources import Answer, Scope, Source

FIELDS = ["summary", "status"]
PAGE = 100


class Jira:
    """A Jira site, with the login of the user."""

    def __init__(self, config: JiraConfig) -> None:
        self.site = config.site
        pair = f"{config.email}:{secrets.read('jira')}".encode()
        self.headers = {"Authorization": "Basic " + base64.b64encode(pair).decode()}

    def post(self, path: str, body: dict) -> dict:
        """Send a request to the site."""
        return http.post(f"{self.site}/rest/api/3/{path}", body, self.headers)

    def search(self, query: str, fields: list[str] = FIELDS) -> Iterator[dict]:
        """Return every card of a search as Jira gives it."""
        body = {"jql": query, "fields": fields, "maxResults": PAGE}
        token = None
        while True:
            page = self.post("search/jql", {**body, "nextPageToken": token} if token else body)
            yield from page["issues"]
            token = page.get("nextPageToken")
            if not token:
                return

    def by_key(self, keys: list[str]) -> Iterator[dict]:
        """Return the cards with some keys. A key that does not exist gives nothing, and no error."""
        for start in range(0, len(keys), PAGE):
            part = keys[start : start + PAGE]
            yield from self.post("issue/bulkfetch", {"issueIdsOrKeys": part, "fields": FIELDS})["issues"]

    def card(self, issue: dict) -> Card:
        """Return a card from an answer of Jira."""
        key, fields = issue["key"], issue["fields"]
        return Card(key, fields["summary"], fields["status"]["name"], f"{self.site}/browse/{key}")


def day_query(day: dt.date) -> str:
    """Return the search of the cards that the user moved or created on a day."""
    # With a date and no time, Jira also takes the whole last day.
    start, end = f"{day} 00:00", f"{day} 23:59"
    return (
        f'status CHANGED BY currentUser() DURING ("{start}", "{end}")'
        f' OR (reporter = currentUser() AND created >= "{start}" AND created <= "{end}")'
    )


def named_cards(jira: Jira, days: list[Day]) -> list[tuple[dt.date, Card]]:
    """Return the cards that the texts of the other sources name. A name that Jira does not know is not a card."""
    named = [(day.date, key) for day in days for key in named_keys(day)]
    known = {issue["key"]: jira.card(issue) for issue in jira.by_key(sorted({key for _, key in named}))}
    return [(date, known[key]) for date, key in named if key in known]


def collect(scope: Scope) -> Answer:
    """Read the cards of each day, then the ones that a commit, a request or a session names."""
    jira = Jira(scope.config.jira)
    moved = [(date, jira.card(issue)) for date in scope.dates for issue in jira.search(day_query(date))]
    return Answer({"cards": moved + named_cards(jira, scope.days)})


# ---------------------------------------------------------------- live

IN_PROGRESS = 'statusCategory = "In Progress"'
# All the states in progress are one category, so this is when the work started.
STARTED = "statuscategorychangedate"


def open_cards(config: Config, query: str) -> list[OpenCard]:
    """Return the cards in progress of a search."""
    jira = Jira(config.jira)
    found = jira.search(f"{query} AND {IN_PROGRESS}", [*FIELDS, "updated", "assignee", STARTED])
    return [open_card(jira.card(issue), issue["fields"]) for issue in found]


def moment(text: str | None) -> dt.datetime | None:
    """Return a time of Jira, or None when a card does not have it."""
    return dt.datetime.strptime(text, "%Y-%m-%dT%H:%M:%S.%f%z") if text else None


def open_card(card: Card, fields: dict) -> OpenCard:
    """Return a card with its person, its last change and the start of its work."""
    person = (fields["assignee"] or {}).get("displayName", "")
    return OpenCard(
        *vars(card).values(), person=person, updated=moment(fields["updated"]), started=moment(fields.get(STARTED))
    )


def own_cards(config: Config) -> list[OpenCard]:
    """Return the cards in progress of the user."""
    return open_cards(config, "assignee = currentUser()")


def team_cards(config: Config) -> list[OpenCard]:
    """Return the cards in progress of the team, or nothing when the config has no team."""
    team = config.jira.team_project
    return open_cards(config, f'project = "{team}"') if team else []


SOURCE = Source("jira", lambda config: config.jira is not None, collect, live={"cards": own_cards, "team": team_cards})

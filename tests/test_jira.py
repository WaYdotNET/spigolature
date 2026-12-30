"""The Jira source, with a false web service."""

import datetime as dt
import io
import json
import urllib.error

import pytest
from conftest import NOW, Repo
from factories import make_config

from spigolature import config, scan
from spigolature.config import JiraConfig
from spigolature.sources import jira as source

ON = """[jira]
enabled = true
site = "https://shop.example"
email = "ada@example.com"
"""


def issue(key, title="The total", status="Done"):
    """Build a card as Jira gives it."""
    return {"key": key, "fields": {"summary": title, "status": {"name": status}}}


class FakeJira:
    """Give saved answers. `moved` has the cards of each day, and `known` the cards that exist."""

    def __init__(self):
        self.moved, self.known, self.error, self.requests = {}, [], None, []

    def __call__(self, request, timeout):
        body = json.loads(request.data)
        self.requests.append((request.full_url, body, request.headers))
        if self.error:
            raise urllib.error.HTTPError(request.full_url, self.error, "no", {}, None)
        return io.BytesIO(json.dumps({"issues": self.answer(body)}).encode())

    def answer(self, body):
        """Return the cards of a search or of some keys."""
        if "jql" in body:
            return [
                card for day, cards in self.moved.items() for card in cards if f'DURING ("{day} 00:00"' in body["jql"]
            ]
        return [card for card in self.known if card["key"] in body["issueIdsOrKeys"]]


@pytest.fixture
def jira(monkeypatch):
    """Put the false service in the place of the network."""
    fake = FakeJira()
    monkeypatch.setattr("urllib.request.urlopen", fake)
    monkeypatch.setenv("SPIGOLATURE_JIRA_TOKEN", "the-token")
    return fake


@pytest.fixture
def run(config_file, vault):
    """Return a function that runs a scan and gives its warnings and the data of today."""

    def start(boxes='["trends"]'):
        path = config_file(after=f"{ON}[home]\nboxes = {boxes}")
        report = scan.run(config.load(path), dt.datetime.fromisoformat(NOW))
        return report.warnings, json.loads((vault / "Spigolature/data/2026/2026-03-10.json").read_text())

    return start


def test_the_cards_that_the_user_moved_on_a_day(run, jira):
    jira.moved = {"2026-03-10": [issue("SHOP-1")], "2026-03-09": [issue("SHOP-2")]}

    _, day = run()

    url = "https://shop.example/browse/SHOP-1"
    assert day["cards"] == [{"key": "SHOP-1", "title": "The total", "status": "Done", "url": url}]


def test_a_key_in_a_commit_adds_its_card_and_a_wrong_key_does_not(run, jira, works):
    Repo(works / "app").commit("SHOP-3 and NOPE-4", "2026-03-10T08:00:00+00:00")
    jira.known = [issue("SHOP-3")]

    _, day = run()

    assert [card["key"] for card in day["cards"]] == ["SHOP-3"]


def test_a_failure_keeps_the_cards_and_never_shows_the_token(run, jira):
    jira.moved = {"2026-03-10": [issue("SHOP-1")]}
    run()
    jira.error = 401

    warnings, day = run()

    assert warnings == [("source_failed", {"source": "jira", "reason": "HTTP 401"})]
    assert ([card["key"] for card in day["cards"]], day["failed"]) == (["SHOP-1"], ["jira"])


def test_no_token_is_a_failure_that_tells_where_to_save_it(run, jira, monkeypatch):
    monkeypatch.delenv("SPIGOLATURE_JIRA_TOKEN")
    monkeypatch.setattr("spigolature.secrets.COMMANDS", {})

    warnings, _ = run()

    assert warnings[0][1]["reason"] == "no token: save it with the name spigolature-jira"
    assert jira.requests == []


def test_the_team_gets_no_request_when_its_box_is_off(run, jira):
    run('["cards"]')

    live = [body["jql"] for _, body, _ in jira.requests if "In Progress" in body.get("jql", "")]
    assert live == ['assignee = currentUser() AND statusCategory = "In Progress"']


def test_a_card_in_progress_tells_when_its_work_started(jira, monkeypatch):
    card = issue("SHOP-1", status="In Progress")
    times = {"updated": "2026-03-09T10:00:00.000+0100", "statuscategorychangedate": "2026-03-02T10:00:00.000+0100"}
    monkeypatch.setattr(
        jira, "answer", lambda body: [{**card, "fields": {**card["fields"], **times, "assignee": None}}]
    )

    (found,) = source.own_cards(make_config(jira=JiraConfig("https://shop.example", "ada@example.com", "")))

    assert found.updated == dt.datetime(2026, 3, 9, 9, tzinfo=dt.UTC)
    assert found.started == dt.datetime(2026, 3, 2, 9, tzinfo=dt.UTC)

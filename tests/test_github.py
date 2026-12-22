"""The GitHub source, with a false `gh` command."""

import datetime as dt
import json

import pytest
from conftest import NOW

from spigolature import config, scan

TODAY = dt.datetime.fromisoformat(NOW)


def node(number, created, merged=None, title="add a page", reviews=()):
    """Build a pull request as GitHub gives it."""
    return {
        "number": number,
        "title": title,
        "url": f"https://github.com/team/shop/pull/{number}",
        "createdAt": created,
        "mergedAt": merged,
        "repository": {"nameWithOwner": "team/shop"},
        "reviews": {"nodes": [{"submittedAt": time} for time in reviews]},
    }


@pytest.fixture
def run(config_file):
    """Return a function that runs a scan with GitHub on."""
    return lambda today=TODAY: scan.run(config.load(config_file(after="[github]\nenabled = true")), today)


@pytest.fixture
def saved(vault):
    """Return a function that reads the data file of a day."""
    return lambda day="2026-03-10": json.loads((vault / f"Spigolature/data/2026/{day}.json").read_text())


@pytest.fixture
def backfill(config_file):
    """Return a function that reads the past with GitHub on."""
    settings = config_file(after="[github]\nenabled = true")
    return lambda since: scan.backfill(
        config.load(settings), dt.date.fromisoformat(since), TODAY, lambda first, last: None
    )


def did(record):
    """Return the actions of each request of a day."""
    return {request["number"]: request["did"] for request in record["requests"]}


def test_the_data_of_a_request(run, github, saved):
    github.answer("own", [node(7, "2026-03-09T22:30:00Z", "2026-03-10T08:00:00Z")])

    run()

    assert saved("2026-03-09")["requests"] == [
        {
            "repo": "team/shop",
            "number": 7,
            "title": "add a page",
            "url": "https://github.com/team/shop/pull/7",
            "opened": "2026-03-09T23:30:00+01:00",
            "merged": "2026-03-10T09:00:00+01:00",
            "did": ["opened"],
        }
    ]
    assert did(saved("2026-03-10")) == {7: ["merged"]}


def test_a_day_ends_at_local_midnight(run, github, saved):
    github.answer("own", [node(7, "2026-03-09T23:00:00Z")])

    run()

    assert did(saved("2026-03-09")) == {}
    assert did(saved("2026-03-10")) == {7: ["opened"]}


def test_a_review_counts_on_each_day_of_a_review(run, github, saved):
    reviews = ["2026-03-08T10:00:00Z", "2026-03-10T10:00:00Z", "2026-03-10T11:00:00Z", None]
    github.answer("reviews", [node(9, "2025-01-01T10:00:00Z", reviews=reviews)])

    run()

    days = ["2026-03-08", "2026-03-09", "2026-03-10"]
    assert [did(saved(day)) for day in days] == [{9: ["reviewed"]}, {}, {9: ["reviewed"]}]


def test_every_page_of_a_search_counts(run, github, saved):
    github.answer("own", [node(1, "2026-03-10T08:00:00Z")], more=True)
    github.answer("own-2", [node(2, "2026-03-10T09:00:00Z")])

    run()

    assert did(saved()) == {1: ["opened"], 2: ["opened"]}


def test_a_request_asks_for_25_items_from_local_midnight_of_the_first_day(run, github):
    run()

    own, reviews = github.calls()[:2]
    assert "first: 25" in own
    assert "is:pr author:@me updated:>=2026-03-04T00:00:00+01:00" in own
    assert "reviewed-by:@me -author:@me" in reviews
    assert 'author: "ada"' in reviews


def test_a_partial_answer_is_a_failure(run, github, saved):
    github.answer("own", [node(1, "2026-03-10T08:00:00Z")])
    github.fail("own", "gh: Resource limits exceeded\nmore text")

    report = run()

    assert report.warnings == [("source_failed", {"source": "github", "reason": "gh: Resource limits exceeded"})]
    assert (saved()["requests"], saved()["failed"]) == ([], ["github"])


def test_a_failure_keeps_the_saved_data(run, github, saved):
    github.answer("own", [node(1, "2026-03-10T08:00:00Z")])
    run()
    github.fail("reviews", "no network")

    run()

    assert (did(saved()), saved()["failed"]) == ({1: ["opened"]}, ["github"])


def test_the_next_good_answer_removes_the_alert(run, github, saved):
    github.fail("own", "no network")
    run()
    github.repair()

    run()

    assert saved()["failed"] == []


def test_a_failure_does_not_touch_a_day_that_github_already_answered_after_its_end(run, github, saved):
    run()
    github.fail("own", "no network")

    run()

    assert (saved("2026-03-09")["done"], saved("2026-03-09")["failed"]) == (["git", "github"], [])
    assert (saved("2026-03-10")["done"], saved("2026-03-10")["failed"]) == ([], ["github"])


def test_a_missing_gh_command_is_a_failure_of_the_source(run, github, monkeypatch, saved):
    (github.folder / "gh").unlink()
    monkeypatch.setenv("PATH", "/usr/bin:/bin")

    assert "gh" in run().warnings[0][1]["reason"]
    assert saved()["failed"] == ["github"]


def test_a_merge_after_the_first_scan_adds_to_the_day(run, github, saved):
    github.answer("own", [node(1, "2026-03-10T08:00:00Z", title="old title")])
    run()
    github.answer("own", [node(1, "2026-03-10T08:00:00Z", "2026-03-10T09:00:00Z", title="new title")])

    run()

    assert did(saved()) == {1: ["merged", "opened"]}
    assert saved()["requests"][0]["title"] == "new title"


def test_a_request_that_github_does_not_give_again_stays(run, github, saved):
    github.answer("own", [node(1, "2026-03-10T08:00:00Z")])
    run()
    github.answer("own", [])

    run()

    assert did(saved()) == {1: ["opened"]}


def test_a_second_run_with_no_news_writes_nothing(run, github):
    github.answer("own", [node(1, "2026-03-10T08:00:00Z")])
    run()

    assert run().files == 0


@pytest.mark.parametrize("after", ["", "[github]\nenabled = false"])
def test_a_source_that_is_off_gets_no_request(config_file, github, after):
    scan.run(config.load(config_file(after=after)), TODAY)

    assert github.calls() == []


def test_a_day_that_is_done_gets_no_request(run, github):
    run()
    before = len(github.calls())

    run()

    assert "author:@me updated:>=2026-03-10T00:00:00+01:00" in github.calls()[before]


def test_the_past_uses_the_days_of_the_action(backfill, github):
    backfill("2026-02-27")

    created, merged, closed, still_open = github.calls()[:4]
    assert "author:@me created:2026-02-27T00:00:00+01:00..2026-02-28T23:59:59+01:00" in created
    assert "author:@me merged:2026-02-27T00:00:00+01:00..2026-02-28T23:59:59+01:00" in merged
    assert "created:<=2026-02-28T23:59:59+01:00 closed:>=2026-02-27T00:00:00+01:00" in closed
    assert "created:<=2026-02-28T23:59:59+01:00 is:open" in still_open


def test_a_second_backfill_asks_nothing(backfill, github):
    backfill("2026-02-27")
    before = len(github.calls())

    backfill("2026-02-27")

    assert len(github.calls()) == before

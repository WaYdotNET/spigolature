"""What GitHub says about the open requests."""

import datetime as dt

import pytest
from factories import make_config

from spigolature.errors import SourceError
from spigolature.sources import github as source


def node(number=1, mergeable="MERGEABLE", checks="SUCCESS", reviews=(), runs=(), asked=(), more_runs=False):
    """Build an open pull request as GitHub gives it."""
    rollup = (
        {"state": checks, "contexts": {"pageInfo": {"hasNextPage": more_runs}, "nodes": list(runs)}} if checks else None
    )
    return {
        "number": number,
        "title": "add a page",
        "url": f"https://github.com/team/shop/pull/{number}",
        "isDraft": False,
        "createdAt": "2026-03-01T08:00:00Z",
        "updatedAt": "2026-03-02T08:00:00Z",
        "author": {"login": "bob"},
        "repository": {"nameWithOwner": "team/shop"},
        "mergeable": mergeable,
        "commits": {"nodes": [{"commit": {"statusCheckRollup": rollup}}]},
        "latestOpinionatedReviews": {
            "nodes": [
                {"state": state, "submittedAt": f"2026-03-0{day}T10:00:00Z", "author": {"__typename": kind}}
                for state, kind, day in reviews
            ]
        },
        "timelineItems": {"nodes": list(asked)},
    }


PERSON, BOT, REFUSED = ("APPROVED", "User", 2), ("APPROVED", "Bot", 5), ("CHANGES_REQUESTED", "User", 3)


def ask_for(day, is_viewer=False):
    """Build the event of a review request."""
    return {"createdAt": f"2026-03-0{day}T10:00:00Z", "requestedReviewer": {"isViewer": is_viewer}}


def check_run(conclusion, day):
    """Build a check of GitHub Actions."""
    return {"conclusion": conclusion, "completedAt": f"2026-03-0{day}T10:00:00Z"}


def on_day(day):
    """Return the moment that the false events of a day have."""
    return dt.datetime(2026, 3, day, 10, tzinfo=dt.UTC)


@pytest.mark.parametrize(
    ("changes", "approved", "problem", "checks_run"),
    [
        ({"reviews": [PERSON]}, True, "", False),
        ({"reviews": [BOT]}, False, "", False),
        ({"reviews": [PERSON, REFUSED]}, True, "changes", False),
        ({"reviews": [PERSON], "mergeable": "CONFLICTING"}, True, "conflict", False),
        ({"reviews": [PERSON], "checks": "FAILURE"}, True, "checks", False),
        ({"reviews": [PERSON], "checks": "PENDING"}, True, "", True),
        ({"reviews": [PERSON], "checks": None}, True, "", False),
    ],
)
def test_the_state_of_an_open_request(github, changes, approved, problem, checks_run):
    github.answer("open", [node(**changes)])

    (found,) = source.own_open(make_config())

    assert (found.approved, found.problem, found.checks_run) == (approved, problem, checks_run)


def test_the_config_can_count_the_review_of_a_bot(github):
    github.answer("open", [node(reviews=[BOT])])

    assert source.own_open(make_config(bots_count_as_review=True))[0].approved


def test_a_review_for_a_team_is_not_for_the_user(github):
    github.answer("asked", [node(1), node(2)])
    github.answer("asked-user", [node(2)])

    assert {item.number: item.for_team for item in source.to_review(make_config())} == {1: True, 2: False}


RED = {"checks": "FAILURE"}


@pytest.mark.parametrize(
    ("changes", "since"),
    [
        ({"reviews": [PERSON, ("APPROVED", "User", 4), BOT]}, on_day(4)),
        ({"reviews": [("APPROVED", "User", 4), REFUSED]}, on_day(3)),
        ({**RED, "runs": [check_run("FAILURE", 6), check_run("SUCCESS", 2), check_run("TIMED_OUT", 5)]}, on_day(5)),
        ({**RED, "runs": [{"state": "ERROR", "createdAt": "2026-03-07T10:00:00Z"}]}, on_day(7)),
        ({"asked": [ask_for(2), ask_for(6)]}, on_day(6)),
        ({"asked": [{"createdAt": "2026-03-04T10:00:00Z"}]}, on_day(4)),
        ({}, dt.datetime(2026, 3, 1, 8, tzinfo=dt.UTC)),
    ],
    ids=["approved", "changes", "red checks", "red status", "asked", "ready", "opened"],
)
def test_the_start_of_a_wait(github, changes, since):
    github.answer("open", [node(**changes)])

    assert source.own_open(make_config())[0].since == since


@pytest.mark.parametrize(
    "changes",
    [
        {"mergeable": "CONFLICTING", "asked": [ask_for(2)]},
        RED,
        {**RED, "runs": [check_run("FAILURE", 6)], "more_runs": True},
        {"reviews": [PERSON], "checks": "PENDING"},
    ],
    ids=["conflict", "red with no time", "red with checks that are not in the answer", "approved and the checks run"],
)
def test_a_wait_with_no_known_start(github, changes):
    github.answer("open", [node(**changes)])

    assert source.own_open(make_config())[0].since is None


def test_the_approval_of_a_bot_starts_the_wait_when_it_counts(github):
    github.answer("open", [node(reviews=[PERSON, BOT])])

    assert source.own_open(make_config(bots_count_as_review=True))[0].since == on_day(5)


def test_a_review_waits_from_the_last_request_to_the_user(github):
    team = {**ask_for(7), "requestedReviewer": None}
    asked = [ask_for(2, is_viewer=True), ask_for(4, is_viewer=True), ask_for(6), team]
    github.answer("asked", [node(1), node(2)])
    github.answer("asked-user", [node(2, asked=asked)])

    assert {item.number: item.since for item in source.to_review(make_config())} == {1: None, 2: on_day(4)}


def test_a_partial_answer_is_a_failure(github):
    github.answer("open", [node()])
    github.fail("open", "gh: Resource limits for this query exceeded")

    with pytest.raises(SourceError, match="Resource limits"):
        source.own_open(make_config())

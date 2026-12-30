"""What GitHub says about the open requests."""

import datetime as dt

import pytest
from factories import make_config

from spigolature.errors import SourceError
from spigolature.sources import github as source


def node(number=1, mergeable="MERGEABLE", checks="SUCCESS", reviews=(), runs=(), asked=(), more_runs=False, **changes):
    """Build an open pull request as GitHub gives it. Somebody was asked for a review, unless the test says another."""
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
        "reviewRequests": {"totalCount": changes.get("requests", 1)},
        "latestReviews": {"nodes": list(changes.get("seen_by", ()))},
    }


PERSON, BOT, REFUSED = ("APPROVED", "User", 2), ("APPROVED", "Bot", 5), ("CHANGES_REQUESTED", "User", 3)


def ask_for(day, is_viewer=False):
    """Build the event of a review request."""
    return {"createdAt": f"2026-03-0{day}T10:00:00Z", "requestedReviewer": {"isViewer": is_viewer}}


def check_run(conclusion, day, name="unit-test"):
    """Build a check of GitHub Actions."""
    return {"name": name, "conclusion": conclusion, "completedAt": f"2026-03-0{day}T10:00:00Z"}


def seen_by(kind, own=False):
    """Build a review of any kind, also a comment."""
    return {"viewerDidAuthor": own, "author": {"__typename": kind}}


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
        ({**RED, "runs": [{"context": "ci/shop", "state": "ERROR", "createdAt": "2026-03-07T10:00:00Z"}]}, on_day(7)),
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


# ---------------------------------------------------------------- who must act

GATE = check_run("FAILURE", 2, "needs-approval")
STATUS_GATE = {"context": "needs-approval", "state": "FAILURE", "createdAt": "2026-03-02T10:00:00Z"}


@pytest.mark.parametrize(
    ("changes", "nobody_asked"),
    [
        ({"requests": 0}, True),
        ({"requests": 1}, False),
        ({"requests": 0, "seen_by": [seen_by("User")]}, False),
        (
            {
                "requests": 0,
                "seen_by": [seen_by("Bot"), seen_by("User", own=True), {**seen_by("User"), "author": None}],
            },
            True,
        ),
    ],
    ids=["nobody", "asked", "a person looked at it", "only a bot, the author and a deleted account"],
)
def test_who_was_asked_for_a_review(github, changes, nobody_asked):
    github.answer("open", [node(**changes)])

    assert source.own_open(make_config())[0].nobody_asked is nobody_asked


@pytest.mark.parametrize(
    ("changes", "problem"),
    [
        ({"runs": [GATE]}, ""),
        ({"runs": [STATUS_GATE]}, ""),
        ({"runs": [GATE, check_run("FAILURE", 3)]}, "checks"),
        ({"runs": [GATE], "more_runs": True}, "checks"),
        ({"runs": []}, "checks"),
        ({"runs": [GATE], "mergeable": "CONFLICTING"}, "conflict"),
    ],
    ids=["only the approval", "a status", "another red check", "a part of the checks", "no check", "conflict"],
)
def test_a_missing_approval_is_not_something_to_repair(github, changes, problem):
    github.answer("open", [node(**RED, **changes)])

    assert source.own_open(make_config(approval_checks=("needs-approval",)))[0].problem == problem


def test_with_no_approval_check_in_the_config_a_red_check_is_something_to_repair(github):
    github.answer("open", [node(**RED, runs=[GATE])])

    assert source.own_open(make_config())[0].problem == "checks"


def test_a_request_that_misses_another_approval_is_not_ready(github):
    github.answer("open", [node(**RED, runs=[GATE], reviews=[PERSON], asked=[ask_for(4)])])

    (found,) = source.own_open(make_config(approval_checks=("needs-approval",)))

    assert (found.approved, found.since) == (False, on_day(4))


def test_the_wait_of_a_repair_starts_from_the_first_check_that_is_really_red(github):
    github.answer("open", [node(**RED, runs=[GATE, check_run("FAILURE", 6)])])

    assert source.own_open(make_config(approval_checks=("needs-approval",)))[0].since == on_day(6)


@pytest.mark.parametrize(
    ("runs", "red"),
    [
        ([check_run("FAILURE", 3), GATE], ("unit-test",)),
        ([check_run("FAILURE", 3, "ci/shop"), check_run("FAILURE", 4, "ci/shop/lint")], ("ci/shop/lint",)),
        ([check_run("FAILURE", 3, "ci/shop"), check_run("FAILURE", 4, "ci/shop-api")], ("ci/shop", "ci/shop-api")),
        ([check_run("FAILURE", 3), check_run("TIMED_OUT", 4)], ("unit-test",)),
        ([check_run("SUCCESS", 3, "lint"), check_run("FAILURE", 3)], ("unit-test",)),
    ],
    ids=["no approval", "a check in another one", "a name that starts the same", "two times", "only the red ones"],
)
def test_the_names_of_the_red_checks(github, runs, red):
    github.answer("open", [node(**RED, runs=runs)])

    assert source.own_open(make_config(approval_checks=("needs-approval",)))[0].red == red


def test_a_part_of_the_checks_gives_no_name(github):
    github.answer("open", [node(**RED, runs=[check_run("FAILURE", 3)], more_runs=True)])

    assert source.own_open(make_config())[0].red == ()


@pytest.mark.parametrize(("mergeable", "unknown"), [("UNKNOWN", True), ("MERGEABLE", False), ("CONFLICTING", False)])
def test_github_can_not_know_yet_if_there_is_a_conflict(github, mergeable, unknown):
    github.answer("open", [node(mergeable=mergeable)])

    assert source.own_open(make_config())[0].conflict_unknown is unknown

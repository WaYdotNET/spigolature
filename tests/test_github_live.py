"""What GitHub says about the open requests."""

import pytest
from factories import make_config

from spigolature.sources import github as source


def node(number=1, mergeable="MERGEABLE", checks="SUCCESS", reviews=()):
    """Build an open pull request as GitHub gives it."""
    rollup = {"state": checks} if checks else None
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
            "nodes": [{"state": state, "author": {"__typename": kind}} for state, kind in reviews]
        },
    }


PERSON, BOT, REFUSED = ("APPROVED", "User"), ("APPROVED", "Bot"), ("CHANGES_REQUESTED", "User")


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

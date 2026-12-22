"""How a new scan adds to a saved day."""

from dataclasses import replace

import pytest
from factories import DATE, make_commit, make_request, make_usage

from spigolature.days import ESTIMATE, Card, Commit, Day, add_records, all_cards, works


def add(kind, saved, scanned):
    """Add some records to a day, and return all of them."""
    return list(getattr(add_records(Day(DATE, **{kind: tuple(saved)}), kind, scanned), kind))


def test_a_new_answer_changes_the_title_of_a_request_and_keeps_its_actions():
    old, new = make_request(1, "opened", title="old"), make_request(1, "merged", title="new")

    assert add("requests", [old], [new]) == [make_request(1, "merged", "opened", title="new")]


def test_the_usage_with_more_messages_wins():
    assert add("usage", [make_usage(messages=5)], [make_usage(messages=9)]) == [make_usage(messages=9)]


def test_a_tool_that_deleted_its_sessions_does_not_lower_the_usage():
    assert add("usage", [make_usage(messages=9)], [make_usage(messages=5)]) == [make_usage(messages=9)]


def test_each_tool_has_its_own_usage():
    saved = [make_usage("claude", messages=9)]

    assert add("usage", saved, [make_usage("omp", messages=5)]) == [*saved, make_usage("omp", messages=5)]


def test_an_estimate_stays_because_no_session_has_it():
    estimate = make_usage(messages=1, role=ESTIMATE)

    assert estimate in add("usage", [estimate], [make_usage(messages=9)])


def test_a_commit_from_an_old_history_does_not_double_the_one_in_git():
    imported = Commit("team/app", None, "", "add a page")
    in_git = make_commit(subject="add a page (#3)")

    assert add("commits", [imported], [in_git]) == [in_git]


def test_two_commits_with_no_time_in_one_repository_are_two():
    imported = [Commit("team/app", None, "", "one"), Commit("team/app", None, "", "two")]

    assert add("commits", imported, []) == imported


def test_a_squash_and_its_commit_are_one_work():
    day = Day(DATE, commits=(make_commit(), make_commit(subject="add a page (#12)", minute=1)))

    assert works(day) == {"team/app": {"add a page": 2}}


@pytest.mark.parametrize(
    ("text", "keys"),
    [
        ("fix(SHOP-12): the total", ["SHOP-12"]),
        ("SHOP-12, OPS-3 and SHOP-12", ["OPS-3", "SHOP-12"]),
        ("read UTF-8 and SHA-256, see RFC-2616", []),
        ("shop-12 is not a key", []),
    ],
)
def test_the_cards_that_a_text_names(text, keys):
    assert [card.key for card in all_cards(Day(DATE, commits=(make_commit(subject=text),)))] == keys


def test_a_card_that_jira_gives_is_not_there_two_times():
    card = Card("SHOP-12", "The total", "Done", "https://example.com")

    assert all_cards(Day(DATE, commits=(make_commit(subject="SHOP-12"),), cards=(card,))) == [card]


def test_a_new_answer_for_a_card_has_its_new_status():
    card = Card("SHOP-12", "The total", "Done", "https://example.com")

    assert add("cards", [card], [replace(card, status="Closed")]) == [replace(card, status="Closed")]

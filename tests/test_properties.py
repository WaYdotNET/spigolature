"""The properties of the notes. The text of the user is always the same."""

import datetime as dt

import pytest
from factories import DATE, make_commit, make_context, make_request, make_usage

from spigolature import periods, properties
from spigolature.days import Card, Day
from spigolature.links import NoteName

TEXT = "\n# My day\n\nrepos: this is my text\n---\nanother part\n"
TOMORROW = DATE + dt.timedelta(days=1)


@pytest.mark.parametrize(
    ("before", "after"),
    [
        ("---\ntags: [a]\nmerged: 1\n---", "---\ntags: [a]\nmerged: 5\n---"),
        ("---\ntags: [a]\n---", "---\ntags: [a]\nmerged: 5\n---"),
        ("---\nmerged:\n  - 1\n  - 2\ntags: [a]\n---", "---\nmerged: 5\ntags: [a]\n---"),
        ("---\nmerged:\n- 1\ntags: [a]\n---", "---\nmerged: 5\ntags: [a]\n---"),
        ("---\nmerged_by: me\n---", "---\nmerged_by: me\nmerged: 5\n---"),
        ("---\n---", "---\nmerged: 5\n---"),
    ],
)
def test_one_property_changes_and_the_others_stay(before, after):
    assert properties.with_properties(before + TEXT, {"merged": "5"}) == after + TEXT


def test_a_note_with_no_properties_gets_them_at_its_top():
    assert properties.with_properties("# My day", {"merged": "5"}) == "---\nmerged: 5\n---\n# My day"


@pytest.mark.parametrize(
    ("items", "text"),
    [
        (["team/app#12", "claude-opus-5"], "[team/app#12, claude-opus-5]"),
        (["a, b", "x: y", "#tag", 'say "hi"'], '["a, b", "x: y", "#tag", "say \\"hi\\""]'),
        ([], "[]"),
    ],
)
def test_a_list_in_yaml(items, text):
    assert properties.flow(items) == text


@pytest.fixture
def note(vault):
    """Return the note of the day of the tests."""
    path = vault / "Diary/2026-03-10.md"
    path.parent.mkdir()
    path.write_text(f"---\ntags: [a]\n---{TEXT}")
    return path


def write(vault, today=TOMORROW, **records):
    """Write the properties of the note of the day."""
    names = {"daily": NoteName("Diary", "YYYY-MM-DD")}
    context = make_context(Day(DATE, **records), today=today, vault=vault, notes=names)
    return properties.write_notes([periods.of_day("daily", DATE)], context, {"team/shop": "work/shop"})


def test_the_properties_of_a_day(vault, note):
    write(
        vault,
        commits=(make_commit("work/shop"), make_commit("me/notes", "fix", 1)),
        requests=(make_request(1, "merged"), make_request(2, "reviewed")),
        cards=(Card("SHOP-1"),),
        usage=(make_usage(cost=1.5),),
    )

    assert (
        note.read_text()
        == f"""---
tags: [a]
description: "Lavoro su shop (1 commit), notes (1 commit). 1 PR unita, 1 review."
repos: [me/notes, work/shop]
ai_tools: [omp]
ai_accounts: [Work]
ai_models: [claude-opus-5]
jira: [SHOP-1]
prs: [team/shop#1, team/shop#2]
merged: 1
reviews: 1
cards: 1
ai_cost: 1.50
---{TEXT}"""
    )


def test_the_note_of_today_does_not_change(vault, note):
    before = note.read_text()

    assert write(vault, today=DATE, commits=(make_commit(),)) == 0
    assert note.read_text() == before


def test_a_note_that_does_not_exist_is_not_created(vault):
    assert write(vault, commits=(make_commit(),)) == 0
    assert list(vault.iterdir()) == []


def test_a_second_write_changes_nothing(vault, note):
    write(vault, commits=(make_commit(),))

    assert write(vault, commits=(make_commit(),)) == 0

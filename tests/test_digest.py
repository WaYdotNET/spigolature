"""The text that a model reviews."""

from factories import DATE, ITALIAN, make_commit, make_context, make_request

from spigolature import digest, periods
from spigolature.days import Card, Day, Document

QUARTER = periods.of_day("quarterly", DATE)


def write(**records):
    """Write the digest of a day with some records."""
    return digest.write(QUARTER, make_context(Day(DATE, **records)))


def merged(repo, *numbers):
    """Build merged requests of a repository."""
    return tuple(make_request(number, "merged", repo=repo, title="work") for number in numbers)


# ---------------------------------------------------------------- places


def test_the_groups_share_the_places():
    groups = {"small": ["s1"], "large": ["l1", "l2", "l3", "l4"], "middle": ["m1", "m2", "m3"]}

    assert digest.shared(groups, 5) == ["l1", "l2", "m1", "m2", "s1"]


def test_with_few_places_the_largest_groups_have_a_title():
    assert digest.shared({"a": ["a1"], "b": ["b1", "b2"], "c": ["c1", "c2", "c3"]}, 2) == ["c1", "b1"]


def test_a_short_list_loses_nothing():
    assert digest.shared({"a": ["a1", "a2"], "b": ["b1"]}, 3) == ["a1", "a2", "b1"]


def test_a_list_has_at_most_150_titles_and_says_how_many_exist():
    text = write(requests=merged("team/a", *range(1, 201)) + merged("team/z", 7))

    assert "PR unite (201)\nPer repository: team/a 200, team/z 1\nTitoli nell'elenco: 150 di 201\n" in text
    assert text.count("\n- team/a#") == 149
    assert "- team/z#7 work" in text


# ---------------------------------------------------------------- lists


def test_the_last_requests_of_a_repository_come_first():
    text = write(requests=merged("team/a", 9, 10, 2))

    assert "- team/a#10 work\n- team/a#9 work\n- team/a#2 work" in text


def test_the_commits_have_the_count_of_every_repository():
    text = write(commits=(make_commit(), make_commit(subject="fix", minute=1), make_commit("me/notes", minute=2)))

    assert "Commit (3)\nPer repository: team/app 2, me/notes 1" in text


def test_the_cards_have_their_projects_and_states():
    cards = (Card("SHOP-9", "Old", "Done"), Card("SHOP-10", "New", "Done"), Card("ENG-1", "Other", "To Do"))

    assert write(cards=cards).splitlines()[-9:-2] == [
        "Card (3)",
        "Per progetto: SHOP 2, ENG 1",
        "Per stato: Done 2, To Do 1",
        "Titoli nell'elenco: 3 di 3",
        "- SHOP-10 New (Done)",
        "- SHOP-9 Old (Done)",
        "- ENG-1 Other (To Do)",
    ]


def test_a_card_with_no_title_is_only_in_the_counts():
    text = write(cards=(Card("SHOP-9", "Old", "Done"), Card("EMB-1")))

    assert "Per progetto: EMB 1, SHOP 1\nPer stato: senza stato 1, Done 1\nTitoli nell'elenco: 1 di 2\n" in text
    assert "- EMB-1" not in text


def test_the_closed_documents_are_in_the_counts():
    documents = (Document("p/a", "plan", "implemented"), Document("p/b", "plan", "draft"))

    text = write(documents=documents)

    assert (
        "1 documenti aperti su 2\nPer stato: draft 1, implemented 1\nTitoli nell'elenco: 1 di 1\n- plan p/b (draft)"
        in text
    )


def test_a_kind_with_no_record_has_only_its_zero():
    assert "PR unite (0)\n\nCard (0)" in write(commits=(make_commit(),))


def test_the_prompt_tells_that_a_list_can_be_a_part():
    assert "I conteggi sono completi" in ITALIAN.say("review_prompt", period="", state="", digest="")

from importlib.resources import files

import pytest
from factories import DATE, make_commit, make_context, make_request, make_session, make_usage

from spigolature import periods
from spigolature.boards import day as board
from spigolature.days import Card, Day, Document

PERIOD = periods.of_day("daily", DATE)


def render(**records):
    """Render the board of a day with some records."""
    return board.render(PERIOD, make_context(Day(DATE, **records)))


def test_the_repositories_and_the_list_of_the_commits():
    commits = (make_commit(), make_commit(subject="fix the page", minute=1), make_commit("me/notes", "write", 2))

    page = render(commits=commits)

    assert "<p>3 commit · 2 repository</p>" in page
    assert (
        '<div class="row"><span title="team/app">app</span><i style="width:100%"></i><b>2</b></div>'
        '<div class="row"><span title="me/notes">notes</span><i style="width:50%"></i><b>1</b></div>'
    ) in page
    # The list is one line: in Live Preview, HTML on more lines goes out of its callout.
    assert page.endswith(
        "> [!spigo-commits]- Commit (3)\n"
        "> <p><b>app</b></p><ul><li>add a page</li><li>fix the page</li></ul>"
        "<p><b>notes</b></p><ul><li>write</li></ul>\n"
    )


def test_the_requests_are_in_two_boxes():
    page = render(
        requests=(make_request(1, "merged", "opened"), make_request(2, "opened"), make_request(3, "reviewed"))
    )

    merged, others = page.index("PR unite (1)"), page.index("PR aperte e review (2)")
    assert merged < page.index("shop#1 · aperta, unita") < others < page.index("shop#2 · aperta")
    assert '<a class="external-link" href="https://github.com/team/shop/pull/3">add a page</a>' in page
    assert "Altre PR" not in page


def test_a_box_shows_five_requests_and_the_list_has_only_the_others():
    page = render(requests=tuple(make_request(number, "merged") for number in range(1, 8)))

    assert "<p>Altre 2 nell'elenco sotto.</p>" in page
    assert "[!spigo-requests]- Altre PR (2)" in page
    assert ("#5 add a page" in page, "#6 add a page" in page) == (False, True)


def test_the_numbers_of_the_day():
    page = render(requests=(make_request(1, "merged", hours=3),), usage=(make_usage(cost=1234.5),))

    assert "<b>1</b><span>PR unite</span>" in page
    assert "<b>3 h</b><span>da apertura a merge</span>" in page
    assert "<b>1.234 $</b><span>AI a listino</span>" in page
    assert "review fatte" not in page


def test_the_cost_has_its_warning_and_the_name_of_the_account():
    page = render(usage=(make_usage(),))

    assert "Non è la spesa reale." in page
    assert "Work 100%" in page


def test_the_cards_the_documents_and_the_sessions():
    page = render(
        cards=(Card("SHOP-1", "The total", "Done", "https://example.com/1"),),
        documents=(Document("plans/2026-03-10-new-page", "plan", "draft"),),
        sessions=(make_session("write <b>"),),
    )

    assert (
        '<li><a class="external-link" href="https://example.com/1">SHOP-1</a> The total <small>Done</small></li>'
        in page
    )
    assert 'href="plans/2026-03-10-new-page">new page</a> <small>plan · draft</small></li>' in page
    assert "write &lt;b&gt;<small>app</small>" in page


def test_a_day_with_no_work_has_only_its_title():
    page = board.render(PERIOD, make_context())

    assert "<h1>Martedì 10 marzo 2026</h1><p>Nessuna attività trovata.</p>" in page
    assert page.count('<div class="spigo">') == 1


def test_a_day_with_no_data_from_a_source_does_not_say_that_there_was_no_work():
    page = render(failed=("github",))

    assert "Nessuna attività" not in page
    assert '<p class="alert">GitHub non ha risposto all\'ultima lettura: qui può mancare qualcosa.</p>' in page


def test_two_repositories_with_the_same_short_name_stay_separate():
    page = render(commits=(make_commit("a/app"), make_commit("b/app", minute=1)))

    assert ">a/app</span>" in page
    assert ">b/app</span>" in page


@pytest.mark.parametrize(
    ("subject", "shown"),
    [
        ("<script>alert(1)</script> & co", "&lt;script&gt;alert(1)&lt;/script&gt; &amp; co"),
        ("1. close [[note]] #tag *now*", "1. close [[note]] #tag *now*"),
        ("https://example.com/a_b_c", "https://example.com/a_b_c"),
    ],
)
def test_a_subject_shows_as_it_is(subject, shown):
    assert f"<ul><li>{shown}</li></ul>" in render(commits=(make_commit(subject=subject),))


@pytest.mark.parametrize("text", ["<b>x</b>", 'x"><b>y'])
def test_no_text_can_add_html(text):
    page = render(
        commits=(make_commit(text, text),),
        requests=(make_request(1, "opened", title=text),),
        cards=(Card("A-1", text, text, "https://example.com"),),
        sessions=(make_session(text, text),),
        usage=(make_usage(project=text),),
    )

    assert text not in page


def test_the_board_of_a_normal_day_has_at_most_16_kb():
    subject = "feat(api): add the new filter to the list of orders, number"
    page = render(
        commits=tuple(make_commit(f"team/service-{number % 6}", f"{subject} {number}", number) for number in range(40)),
        requests=tuple(make_request(number, "opened", "merged", title=f"{subject} {number}") for number in range(8)),
        cards=tuple(
            Card(f"SHOP-{number}", subject, "In Progress", "https://example.com/SHOP-1") for number in range(8)
        ),
        sessions=tuple(make_session(f"{subject} {number}", number=number) for number in range(5)),
        usage=tuple(make_usage(project=f"service-{number}") for number in range(6)),
    )

    assert len(page.encode()) <= 16 * 1024


def test_the_style_has_at_most_12_kb():
    assert len(files("spigolature").joinpath("style.css").read_bytes()) <= 12 * 1024


def test_the_closed_lists_take_a_callout_color_of_obsidian():
    """Old versions of Obsidian want three numbers in this variable, and new ones want a color."""
    style = files("spigolature").joinpath("style.css").read_text(encoding="utf-8")

    assert "--callout-color: var(--callout-example);" in style
    assert "-rgb" not in style

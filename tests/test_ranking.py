"""The ranking of the AI usage, and the names of the projects."""

from dataclasses import replace

import pytest
from factories import make_context, make_usage

from spigolature.boards import parts, ranking
from spigolature.sources.git import repository_of

BILLION = 10**9


def usage(tokens, **changes):
    """Build a row with some tokens and no cache."""
    return make_usage(**{"input": tokens, "output": 0, "cache_read": 0, "cache_write": 0, **changes})


def render(now, before=(), context=None):
    """Render the ranking of two windows."""
    return ranking.render(ranking.Window(now, before), context or make_context(), 30)


def outside(*folders):
    """Build a context where some folders are not in a repository."""
    return replace(make_context(), repository_of=lambda name: "" if name in folders else name)


def test_the_model_with_more_tokens_is_first():
    page = render([usage(1 * BILLION, model="claude-a"), usage(4 * BILLION, model="claude-b")])

    assert '<span title="b">b</span><i style="width:100%"></i><b>4,0 mld</b>' in page
    assert '<span title="a">a</span><i style="width:25%"></i><b>1,0 mld</b>' in page
    assert page.index(">b</span>") < page.index(">a</span>")


@pytest.mark.parametrize(
    ("before", "shown"),
    [
        ([usage(50, tool="omp")], "×2,0"),
        ([usage(200, tool="omp")], "−50%"),
        ([usage(50, tool="claude")], "nuovo"),
        ([], ""),
    ],
    ids=["more", "less", "new", "no data before"],
)
def test_the_change_of_a_tool(before, shown):
    assert f'<span title="omp">omp</span><i style="width:100%"></i><b>0,1 mila</b><small>{shown}</small>' in render(
        [usage(100, tool="omp")], before
    )


def test_the_title_tells_how_many_tokens_come_from_the_cache():
    page = render([usage(1_000_000, cache_read=3_000_000, cost=12.0)])

    assert "4,0 mln di token, 75% riletti dalla cache · AI: 12 $ di listino" in page


def test_a_folder_that_is_not_a_repository_is_a_line_and_not_a_project():
    now = [usage(300, area="", project="team"), usage(100, area="team", project="app")]

    page = render(now, context=outside("team"))

    assert '<span title="app">app</span><i style="width:100%"></i>' in page
    assert 'title="team"' not in page
    assert "Fuori dai repository: 0,3 mila (75%), da team/" in page


def test_two_projects_with_the_same_short_name_stay_separate():
    page = render([usage(2, area="a"), usage(1, area="b")])

    assert ">a/app</span>" in page
    assert ">b/app</span>" in page


def test_the_cost_of_a_folder_is_not_in_the_repository_with_the_same_name():
    rows = [usage(1, area="", project="team", cost=3.0), usage(1, area="team", project="team", cost=1.0)]

    page = parts.usage_card(rows, outside("team"))

    assert "cartella team/ 75%" in page
    assert "team 25%" in page


def test_a_tool_that_this_version_does_not_know_keeps_its_name():
    assert '<span title="other-tool">' in render([usage(1, tool="other-tool")])


def test_no_tokens_give_no_ranking():
    assert render([]) == ""


# ---------------------------------------------------------------- folders


def test_the_repository_of_a_folder(works):
    for name in ("team/app/.git", "team/app/src", "alone/.git"):
        (works / name).mkdir(parents=True)

    names = ("team/app", "team/app/src", "alone", "team", "gone/x")

    assert [repository_of(name, (works,)) for name in names] == ["team/app", "team/app", "alone", "", "gone/x"]

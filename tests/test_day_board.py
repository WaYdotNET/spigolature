import datetime as dt
from importlib.resources import files

import pytest

from spigolature import texts
from spigolature.boards import day as board
from spigolature.days import Commit, Day, Request

DATE = dt.date(2026, 3, 10)
ITALIAN = texts.load(["it"])


def commit(repo="team/app", subject="add a page", minute=0):
    """Build a commit of the day."""
    time = dt.datetime(2026, 3, 10, 9, 0, tzinfo=dt.UTC) + dt.timedelta(minutes=minute)
    return Commit(repo, time, f"{minute:040x}", subject)


def request(number, *did, repo="team/shop", title="add a page"):
    """Build a pull request of the day."""
    time = dt.datetime(2026, 3, 10, 9, 0, tzinfo=dt.UTC)
    return Request(repo, number, title, f"https://github.com/{repo}/pull/{number}", time, time, did)


def test_the_requests_of_a_day():
    day = Day(DATE, requests=(request(1, "merged", "opened"), request(2, "opened"), request(3, "reviewed")))

    assert board.render(day, ITALIAN) == """---
cssclasses: [spigolature]
---

<div class="spigo"><header><h1>Martedì 10 marzo 2026</h1><p>2 PR aperte · 1 PR unita · 1 review</p></header></div>

<div class="spigo"><div class="cards"><section class="card"><h3>PR unite (1)</h3>\
<div class="item"><a class="external-link" href="https://github.com/team/shop/pull/1">add a page</a>\
<small>shop#1 · aperta, unita</small></div></section>\
<section class="card"><h3>PR aperte e review (2)</h3>\
<div class="item"><a class="external-link" href="https://github.com/team/shop/pull/2">add a page</a>\
<small>shop#2 · aperta</small></div>\
<div class="item"><a class="external-link" href="https://github.com/team/shop/pull/3">add a page</a>\
<small>shop#3 · review</small></div></section></div></div>

> [!spigo-requests]- Tutte le PR (3)
> <p><b>shop</b></p><ul>
> <li><a class="external-link" href="https://github.com/team/shop/pull/1">#1 add a page</a></li>
> <li><a class="external-link" href="https://github.com/team/shop/pull/2">#2 add a page</a></li>
> <li><a class="external-link" href="https://github.com/team/shop/pull/3">#3 add a page</a></li>
> </ul>
"""


def test_a_box_shows_five_requests_and_tells_how_many_it_hides():
    page = board.render(Day(DATE, requests=tuple(request(number, "merged") for number in range(1, 8))), ITALIAN)

    assert "<h3>PR unite (7)</h3>" in page
    assert page.count('class="item"') == 5
    assert "<p>Altre 2 nell'elenco sotto.</p>" in page


def test_a_title_of_a_request_cannot_add_html():
    page = board.render(Day(DATE, requests=(request(1, "opened", title="<b>x</b>"),)), ITALIAN)

    assert "<b>x</b>" not in page
    assert ">&lt;b&gt;x&lt;/b&gt;</a>" in page


def test_a_day_with_no_data_from_a_source_does_not_say_that_there_was_no_work():
    page = board.render(Day(DATE, failed=("github",)), ITALIAN)

    assert "Nessuna attività" not in page
    assert '<p class="alert">GitHub non ha risposto all\'ultima lettura: qui può mancare qualcosa.</p>' in page


def test_the_board_of_a_day():
    day = Day(DATE, (commit(), commit(subject="fix the page", minute=1), commit("me/notes", "write", 2)))

    assert board.render(day, ITALIAN) == """---
cssclasses: [spigolature]
---

<div class="spigo"><header><h1>Martedì 10 marzo 2026</h1><p>3 commit · 2 repository</p></header></div>

<div class="spigo"><div class="cards"><section class="card"><h3>Commit per repository</h3>\
<div class="row"><span title="team/app">app</span><i style="width:100%"></i><b>2</b></div>\
<div class="row"><span title="me/notes">notes</span><i style="width:50%"></i><b>1</b></div></section></div></div>

> [!spigo-commits]- Commit (3)
> <p><b>app</b></p><ul>
> <li>add a page</li>
> <li>fix the page</li>
> </ul>
> <p><b>notes</b></p><ul>
> <li>write</li>
> </ul>
"""


def test_a_squash_and_its_commit_count_as_one_work():
    squash = commit(subject="add a page (#12)", minute=1)
    day = Day(DATE, (commit(), squash, commit(subject="fix", minute=2)))

    page = board.render(day, ITALIAN)

    assert "<p>2 commit · 1 repository</p>" in page
    assert "> <li>add a page ×2</li>\n> <li>fix</li>\n" in page


def test_a_day_with_no_work_has_only_its_title():
    assert board.render(Day(DATE), ITALIAN) == """---
cssclasses: [spigolature]
---

<div class="spigo"><header><h1>Martedì 10 marzo 2026</h1><p>Nessuna attività trovata.</p></header></div>
"""


def test_two_repositories_with_the_same_short_name_stay_separate():
    page = board.render(Day(DATE, (commit("a/app"), commit("b/app", minute=1))), ITALIAN)

    assert ">a/app</span>" in page
    assert ">b/app</span>" in page


@pytest.mark.parametrize(("subject", "shown"), [
    ("<script>alert(1)</script> & co", "&lt;script&gt;alert(1)&lt;/script&gt; &amp; co"),
    ("1. close [[note]] #tag *now*", "1. close [[note]] #tag *now*"),
    ("https://example.com/a_b_c", "https://example.com/a_b_c"),
])
def test_a_subject_shows_as_it_is(subject, shown):
    assert f"\n> <li>{shown}</li>\n" in board.render(Day(DATE, (commit(subject=subject),)), ITALIAN)


def test_a_repository_name_cannot_add_html():
    page = board.render(Day(DATE, (commit('x"><b>y'),)), ITALIAN)

    assert '<span title="x&quot;&gt;&lt;b&gt;y">x&quot;&gt;&lt;b&gt;y</span>' in page


def test_the_board_of_a_busy_day_has_at_most_10_kb():
    commits = [commit(f"team/service-{number % 8}", f"feat(api): add the filter {number} to the list of orders", number)
               for number in range(80)]

    assert len(board.render(Day(DATE, tuple(commits)), ITALIAN).encode()) <= 10 * 1024


def test_the_style_has_at_most_12_kb():
    assert len(files("spigolature").joinpath("style.css").read_bytes()) <= 12 * 1024

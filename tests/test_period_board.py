import datetime as dt

import pytest
from factories import DATE, make_commit, make_context, make_request, make_usage

from spigolature import periods
from spigolature.boards import period as board
from spigolature.days import Card, Day, Document
from spigolature.links import NoteName


def week_day(weeks_ago, merged=0, **records):
    """Build a day of a week before, with some merged requests."""
    date = DATE - dt.timedelta(days=7 * weeks_ago)
    requests = tuple(make_request(100 * weeks_ago + number, "merged") for number in range(merged))
    return Day(date, commits=(make_commit(date=date),), requests=requests, **records)


def render(kind, *days, **changes):
    """Render the period of the first day."""
    return board.render(periods.of_day(kind, days[0].date), make_context(*days, **changes))


def test_a_complete_week_has_a_judgment():
    page = render("weekly", week_day(0, 6), week_day(1, 2), week_day(2, 4), today=dt.date(2026, 3, 16))

    assert '<b>6</b><span>PR unite</span><small class="good">↑ di solito 3</small>' in page
    assert "in corso" not in page


def test_a_week_that_is_not_complete_says_it_and_has_no_judgment():
    page = render("weekly", week_day(0, 1), week_day(1, 3), today=dt.date(2026, 3, 11))

    assert "<p>in corso · 1 giorno di lavoro" in page
    assert "<b>1</b><span>PR unite</span><small>di solito 3</small>" in page


@pytest.mark.parametrize("kind", ["weekly", "monthly", "quarterly", "yearly"])
def test_a_period_says_how_many_requests_were_opened(kind):
    found = (make_request(1, "opened", "merged"), make_request(2, "opened"))

    assert "<span>PR unite</span><small>2 aperte</small>" in render(kind, Day(DATE, requests=found))


def test_the_parts_of_a_month_are_its_weeks():
    page = render("monthly", week_day(0), week_day(1))

    assert "Commit per settimana" in page
    assert 'href="Spigolature/boards/weekly/2026-W11">settimana 11</a>' in page


def test_the_links_to_the_periods_with_work_on_the_two_sides():
    page = board.render(periods.of_day("weekly", DATE), make_context(week_day(0), week_day(3)))

    assert 'href="Spigolature/boards/weekly/2026-W08" title="Settimana 8' in page
    assert "›" not in page


@pytest.mark.parametrize(
    ("kind", "lists"),
    [("weekly", (True, True)), ("monthly", (False, False)), ("quarterly", (False, False)), ("yearly", (False, False))],
)
def test_only_the_week_has_the_lists(kind, lists):
    page = render(kind, week_day(0, 1, cards=(Card("SHOP-1"),)))

    assert ("[!spigo-requests]- PR (1)" in page, "[!spigo-cards]- Card (1)" in page) == lists


def test_the_open_documents():
    found = (Document("p/2026-03-10-new", "spec", "draft"), Document("p/2026-03-10-old", "spec", "implemented"))

    page = render("yearly", week_day(0, documents=found))

    assert "1 documenti aperti su 2" in page
    assert ">new</a><small>spec · draft</small>" in page


def test_an_estimate_in_the_cost_is_visible():
    assert "Una parte è una stima." in render("yearly", week_day(0, usage=(make_usage(role="estimate"),)))


def test_a_link_goes_to_the_note_of_the_user_when_it_exists(vault):
    (vault / "Diary").mkdir()
    (vault / "Diary/2026-03-marzo.md").touch()
    notes = {"monthly": NoteName("Diary", "YYYY-MM-MMMM"), "yearly": NoteName("Diary", "YYYY")}

    page = render("weekly", week_day(0), vault=vault, notes=notes)

    assert 'href="Diary/2026-03-marzo">Mese</a>' in page
    assert 'href="Spigolature/boards/yearly/2026">Anno</a>' in page

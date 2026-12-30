import datetime as dt
import sys

import pytest
from factories import DATE, make_commit, make_context, make_request

from spigolature import periods, review
from spigolature.boards import report
from spigolature.days import Card, Day
from spigolature.errors import SourceError
from spigolature.review import Review

QUARTER = periods.of_day("quarterly", DATE)
MONDAY = dt.date(2026, 3, 16)


def work(date, *keys):
    """Build a day with some cards."""
    return Day(date, commits=(make_commit(date=date),), cards=tuple(map(Card, keys)))


# ---------------------------------------------------------------- report


def test_the_report_has_the_change_from_the_week_before():
    page = report.render(make_context(work(dt.date(2026, 3, 3), "A-1"), work(DATE, "A-1", "A-2", "A-3"), today=MONDAY))

    week = page[page.index(">settimana 11</a>") :]
    assert week.startswith(">settimana 11</a></th><td>3</td><td>+2</td><td>1</td>")


def test_a_period_that_is_not_complete_has_no_change():
    page = report.render(make_context(work(dt.date(2026, 3, 3), "A-1"), work(DATE), today=DATE))

    assert ">settimana 11</a></th><td>0</td><td>–</td>" in page


def test_the_report_does_not_say_how_many_requests_were_opened():
    page = report.render(make_context(Day(DATE, requests=(make_request(1, "opened", "merged"),))))

    assert "PR unite" in page
    assert "aperta</small>" not in page


def test_each_year_has_its_own_list():
    page = report.render(make_context(work(dt.date(2025, 6, 3)), work(DATE)))

    assert page.index("[!spigo-report]- 2026") < page.index("[!spigo-report]- 2025")


# ---------------------------------------------------------------- review


@pytest.mark.parametrize(
    ("old", "is_open", "today", "due"),
    [
        (None, True, DATE, True),
        (Review("2026-Q1", "2026-03-09", False, "x"), True, DATE, False),
        (Review("2026-Q1", "2026-03-09", False, "x"), True, MONDAY, True),
        (Review("2026-Q1", "2026-03-16", False, "x"), True, MONDAY, False),
        (Review("2026-Q1", "2026-03-30", False, "x"), False, dt.date(2026, 4, 1), True),
        (Review("2026-Q1", "2026-04-01", True, "x"), False, dt.date(2026, 4, 6), False),
    ],
)
def test_when_a_period_needs_a_review(old, is_open, today, due):
    assert review.is_due(old, is_open, today) is due


def command(code):
    """Return a command that runs some Python."""
    return (sys.executable, "-c", code)


def test_the_model_gets_the_work_and_its_text_goes_on_the_board(tmp_path):
    context = make_context(Day(DATE, requests=(make_request(1, "merged", title="the new filter"),)))
    echo = command("import sys; text = sys.stdin.read(); print('### Riepilogo', 'the new filter' in text)")

    review.write(echo, QUARTER, context, tmp_path)

    assert review.load(tmp_path, QUARTER) == Review("2026-Q1", "2026-03-10", False, "### Riepilogo True")
    page = review.load_all(tmp_path, context.texts)["2026-Q1"]
    assert page.endswith("_Scritta da un modello il 2026-03-10. Periodo in corso._\n\n### Riepilogo True")


@pytest.mark.parametrize("code", ["raise SystemExit(3)", "pass"])
def test_a_command_that_fails_or_says_nothing_keeps_the_old_review(tmp_path, code):
    old = Review("2026-Q1", "2026-03-02", False, "the old text")
    review.save(tmp_path, QUARTER, old)

    with pytest.raises(SourceError):
        review.write(command(code), QUARTER, make_context(work(DATE)), tmp_path)

    assert review.load(tmp_path, QUARTER) == old

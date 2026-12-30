"""The sums of the periods, with values worked out by hand."""

import datetime as dt
from dataclasses import replace

import pytest
from factories import DATE, make_commit, make_request, make_reviewed, make_session, make_usage

from spigolature import periods
from spigolature.days import Card, Day
from spigolature.totals import Book, add

NEXT = DATE + dt.timedelta(days=1)


def test_a_request_and_a_card_on_two_days_count_one_time():
    first = Day(DATE, requests=(make_request(1, "opened"),), cards=(Card("SHOP-1"),))
    second = Day(NEXT, requests=(make_request(1, "merged"),), cards=(Card("SHOP-1", "Total", "Done", "url"),))

    totals = add([first, second])

    assert [request.did for request in totals.requests] == [("merged", "opened")]
    assert totals.cards == (Card("SHOP-1", "Total", "Done", "url"),)


def test_the_numbers_of_a_week():
    first = Day(DATE, commits=(make_commit(), make_commit(subject="fix", minute=1)), usage=(make_usage(cost=6.0),))
    requests = (make_request(1, "merged", hours=1), make_request(2, "merged", hours=4))
    second = Day(NEXT, commits=(make_commit(),), requests=requests, sessions=(make_session(),))

    totals = Book({DATE: first, NEXT: second}, NEXT).totals(periods.of_day("weekly", DATE))

    assert (totals.days, totals.commits, totals.sessions) == (2, 3, 1)
    assert (totals.merge_hours, totals.cost, totals.cost_of_merge) == (2.5, 6.0, 3.0)


def test_one_merge_in_four_goes_over_the_slow_time():
    requests = tuple(make_request(number, "merged", hours=number) for number in (1, 2, 3, 4, 100))

    totals = add([Day(DATE, requests=requests)])

    assert (totals.merge_hours, totals.slow_merge_hours) == (3.0, 4.0)


def test_the_time_to_merge_has_two_parts_for_the_requests_with_a_review():
    reviewed = (
        make_reviewed(1, wait=1, after=6),
        make_reviewed(2, wait=3, after=2),
        make_reviewed(3, wait=20, after=4),
    )

    totals = add([Day(DATE, requests=(*reviewed, make_request(4, "merged"), make_request(5, "opened")))])

    assert (totals.review_wait_hours, totals.after_review_hours) == (3.0, 4.0)
    assert [request.number for request in totals.reviewed_merges] == [1, 2, 3]


def test_an_old_file_of_the_merge_does_not_delete_the_times_of_the_review():
    known = make_reviewed(1, wait=3, after=2)
    opening = Day(DATE, requests=(replace(known, did=("opened",)),))
    old_merge = Day(NEXT, requests=(replace(known, ready=None, first_review=None),))

    totals = add([opening, old_merge])

    assert (totals.review_wait_hours, totals.after_review_hours) == (3.0, 2.0)


def test_a_week_with_no_review_has_no_parts():
    totals = add([Day(DATE, requests=(make_request(1, "merged"),))])

    assert (totals.review_wait_hours, totals.after_review_hours) == (None, None)


def test_a_week_with_no_merge_has_no_time_and_no_cost_for_a_merge():
    totals = add([Day(DATE, usage=(make_usage(),))], DATE)

    assert (totals.merge_hours, totals.cost_of_merge) == (None, None)


def test_a_merge_before_the_first_cost_does_not_make_the_cost_of_a_merge_lower():
    first = Day(DATE, requests=(make_request(1, "merged"), make_request(2, "merged")))
    second = Day(NEXT, requests=(make_request(3, "merged"),), usage=(make_usage(cost=6.0),))

    totals = Book({DATE: first, NEXT: second}, NEXT).totals(periods.of_day("weekly", DATE))

    assert totals.cost_of_merge == 6.0


def test_a_few_days_with_a_cost_long_before_the_others_are_not_the_start():
    alone = [dt.date(2026, 1, 11), dt.date(2026, 1, 12)]
    regular = [dt.date(2026, 3, day) for day in (2, 3, 4, 5, 6)]

    book = Book({date: Day(date, usage=(make_usage(),)) for date in (*alone, *regular)}, regular[-1])

    assert book.measured == dt.date(2026, 3, 2)


def test_a_cost_that_is_never_regular_starts_on_its_first_day():
    dates = [dt.date(2026, 1, 11), dt.date(2026, 3, 2)]

    assert Book({date: Day(date, usage=(make_usage(),)) for date in dates}, dates[-1]).measured == dates[0]


def test_a_year_until_a_day_leaves_out_the_days_after_it():
    dates = [dt.date(2025, 3, 10), dt.date(2025, 3, 11)]
    book = Book({date: Day(date, requests=(make_request(date.day, "merged"),)) for date in dates}, DATE)

    totals = book.until(periods.of_day("yearly", dates[0]), DATE)

    assert [request.number for request in totals.requests] == [10]


def test_a_document_alone_is_not_a_day_of_work():
    from spigolature.days import Document

    assert add([Day(DATE, documents=(Document("a", "spec", "draft"),))]).days == 0


def test_the_day_before_is_the_last_one_with_work():
    friday, monday = dt.date(2026, 3, 6), dt.date(2026, 3, 9)
    book = Book({date: Day(date, commits=(make_commit(date=date),)) for date in (friday, monday)}, monday)

    assert book.near(periods.of_day("daily", monday), -1).first == friday
    assert book.near(periods.of_day("daily", friday), -1) is None


@pytest.mark.parametrize(("today", "is_open"), [("2026-03-15", True), ("2026-03-16", False)])
def test_a_week_is_open_until_its_last_day_ends(today, is_open):
    assert Book({}, dt.date.fromisoformat(today)).is_open(periods.of_day("weekly", DATE)) is is_open


def test_the_history_stops_at_the_first_day_with_work():
    book = Book({DATE: Day(DATE, commits=(make_commit(),))}, DATE)

    assert len(book.history(periods.of_day("weekly", DATE), 8)) == 1

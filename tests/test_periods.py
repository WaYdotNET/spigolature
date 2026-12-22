import datetime as dt

import pytest
from factories import ITALIAN

from spigolature import periods


def day(text):
    """Return a date."""
    return dt.date.fromisoformat(text)


@pytest.mark.parametrize(
    ("kind", "date", "label", "first", "last"),
    [
        ("daily", "2026-03-10", "2026-03-10", "2026-03-10", "2026-03-10"),
        ("weekly", "2026-03-10", "2026-W11", "2026-03-09", "2026-03-15"),
        ("weekly", "2026-12-31", "2026-W53", "2026-12-28", "2027-01-03"),
        ("weekly", "2027-01-03", "2026-W53", "2026-12-28", "2027-01-03"),
        ("weekly", "2024-12-30", "2025-W01", "2024-12-30", "2025-01-05"),
        ("monthly", "2028-02-10", "2028-02", "2028-02-01", "2028-02-29"),
        ("monthly", "2026-12-10", "2026-12", "2026-12-01", "2026-12-31"),
        ("quarterly", "2026-05-10", "2026-Q2", "2026-04-01", "2026-06-30"),
        ("quarterly", "2026-12-31", "2026-Q4", "2026-10-01", "2026-12-31"),
        ("yearly", "2026-05-10", "2026", "2026-01-01", "2026-12-31"),
    ],
)
def test_the_period_of_a_day(kind, date, label, first, last):
    assert periods.of_day(kind, day(date)) == periods.Period(kind, label, day(first), day(last))


@pytest.mark.parametrize(
    ("kind", "date", "before", "after"),
    [("weekly", "2027-01-01", "2026-W52", "2027-W01"), ("quarterly", "2026-01-01", "2025-Q4", "2026-Q2")],
)
def test_the_periods_near(kind, date, before, after):
    period = periods.of_day(kind, day(date))

    assert (periods.before(period).label, periods.after(period).label) == (before, after)


def test_the_weeks_of_a_month_include_the_ones_that_start_before_it():
    weeks = [week.label for week in periods.children(periods.of_day("monthly", day("2026-04-10")))]

    assert weeks == ["2026-W14", "2026-W15", "2026-W16", "2026-W17", "2026-W18"]


@pytest.mark.parametrize(
    ("kind", "name"),
    [
        ("daily", "Martedì 10 marzo 2026"),
        ("weekly", "Settimana 11, 9 marzo – 15 marzo"),
        ("monthly", "Marzo 2026"),
        ("quarterly", "1° trimestre 2026"),
        ("yearly", "2026"),
    ],
)
def test_the_name_of_a_period(kind, name):
    assert ITALIAN.period(periods.of_day(kind, day("2026-03-10"))) == name

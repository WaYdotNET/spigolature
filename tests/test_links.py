import datetime as dt

import pytest
from factories import ITALIAN

from spigolature import periods
from spigolature.links import fill


@pytest.mark.parametrize(
    ("kind", "pattern", "name"),
    [
        ("daily", "YYYY/MM-MMMM/YYYY-MM-DD-dddd", "2027/01-gennaio/2027-01-01-venerdì"),
        ("weekly", "GGGG/GGGG-[W]WW", "2026/2026-W53"),
        ("weekly", "gggg-[W]ww", "2026-W53"),
        ("quarterly", "YYYY-[Q]Q", "2027-Q1"),
        ("monthly", "[Month of] MMM YYYY", "Month of gen 2027"),
    ],
)
def test_a_format_of_obsidian(kind, pattern, name):
    assert fill(pattern, periods.of_day(kind, dt.date(2027, 1, 1)), ITALIAN) == name

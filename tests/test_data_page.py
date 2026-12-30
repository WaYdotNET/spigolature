"""The page that describes the day file."""

import datetime as dt
import json
import re
from dataclasses import fields
from pathlib import Path

import pytest

from spigolature import store
from spigolature.days import Day

PAGE = (Path(__file__).parents[1] / "docs/data.md").read_text(encoding="utf-8")
KEY = re.compile(r"^\| `(\w+)` \|", re.M)


def keys_below(title):
    """Return the keys in the table of a section."""
    return KEY.findall(PAGE.partition(f"\n## {title}\n")[2].partition("\n## ")[0])


def test_the_page_has_each_key_of_a_day():
    assert keys_below("The day") == list(store.day_record(Day(dt.date(2026, 3, 10))))


@pytest.mark.parametrize(("name", "kind"), store.KINDS.items())
def test_the_page_has_each_key_of_a_record(name, kind):
    assert keys_below(f"`{name}`") == [field.name for field in fields(kind)]


def test_the_example_is_a_day_file(tmp_path):
    example = PAGE.partition("```json\n")[2].partition("```")[0]
    path = tmp_path / "day.json"
    path.write_text(example, encoding="utf-8")

    day = store.read_day(path, dt.date(2026, 3, 10))

    assert json.loads(json.dumps(store.day_record(day))) == json.loads(example)

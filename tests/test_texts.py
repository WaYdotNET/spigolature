import datetime as dt
import tomllib

import pytest

from spigolature import periods, texts
from spigolature.errors import UserError


def test_a_word_that_the_first_language_does_not_have_comes_from_the_second(tmp_path):
    (tmp_path / "aa.toml").write_text('one = "first one"')
    (tmp_path / "bb.toml").write_text('one = "second one"\ntwo = "second two"')

    words = texts.load(["aa", "bb"], tmp_path)

    assert (words.say("one"), words.say("two")) == ("first one", "second two")


def test_every_language_has_the_same_words():
    keys = {name: set(tomllib.loads((texts.FOLDER / f"{name}.toml").read_text())) for name in texts.available()}

    assert keys["it"] == keys["en"]


@pytest.mark.parametrize(
    ("language", "name", "one", "many"),
    [
        ("it", "Venerdì 1 maggio 2026", "1 commit", "2 commit"),
        ("en", "Friday 1 May 2026", "1 commit", "2 commits"),
    ],
)
def test_days_and_numbers(language, name, one, many):
    words = texts.load([language])

    assert words.period(periods.of_day("daily", dt.date(2026, 5, 1))) == name
    assert (words.count("commits", 1), words.count("commits", 2)) == (one, many)


def test_an_unknown_language_is_an_error():
    with pytest.raises(UserError, match="config_no_language"):
        texts.load(["xx"])

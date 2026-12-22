import datetime as dt
from html.parser import HTMLParser

import pytest
from conftest import NOW

from spigolature import demo, texts
from spigolature.cli import main

MOMENT = dt.datetime.fromisoformat(NOW)


class Balance(HTMLParser):
    """Check that each tag closes in the right order."""

    def __init__(self):
        super().__init__()
        self.open = []

    def handle_starttag(self, tag, attrs):
        self.open.append(tag)

    def handle_endtag(self, tag):
        assert self.open.pop() == tag


def contents(folder):
    """Return every file of a vault."""
    return {path.relative_to(folder): path.read_bytes() for path in folder.rglob("*") if path.is_file()}


@pytest.mark.parametrize("language", texts.available())
def test_every_board_of_the_demo_is_good_html(tmp_path, language):
    demo.make(tmp_path / "v", [language], MOMENT)

    boards = list((tmp_path / "v/Spigolature/boards").rglob("*.md"))
    for path in boards:
        balance = Balance()
        balance.feed(path.read_text())
        assert balance.open == [], path
    assert {path.parent.name for path in boards} >= {"daily", "weekly", "monthly", "quarterly", "yearly"}


def test_the_demo_is_always_the_same(tmp_path):
    for name in ("a", "b"):
        demo.make(tmp_path / name, ["en"], MOMENT)

    assert contents(tmp_path / "a") == contents(tmp_path / "b")


def test_the_demo_does_not_write_in_a_vault_that_exists(vault, capsys):
    (vault / "mine.md").write_text("text")

    assert main(["demo", str(vault)]) == 1
    assert [path.name for path in vault.iterdir()] == ["mine.md"]

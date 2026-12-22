import tomllib

import pytest

from spigolature import toml

FILE = """# my notes
vault = "/a"  # the big one

[git]
roots = ["/w"]

[jira]
enabled = false  # not now
site = "https://x"
"""


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("jira.enabled", True),
        ("jira.email", "a@b"),
        ("vault", "/b"),
        ("properties", True),
        ("linear.enabled", True),
        ("notes.daily.format", 'say "x"'),
        ("ai.accounts", {"a b": "Work"}),
    ],
)
def test_one_value_changes_and_the_others_stay(name, value):
    text = toml.with_value(FILE, name, value)

    expected = tomllib.loads(FILE)
    *sections, last = name.split(".")
    table = expected
    for section in sections:
        table = table.setdefault(section, {})
    table[last] = value
    assert tomllib.loads(text) == expected
    assert text.startswith("# my notes")


def test_a_new_file():
    values = {"vault": "/a", "git.roots": ["/w", "/x"], "git.exclude": [], "properties": False}

    assert (
        toml.document(values)
        == """vault = "/a"
properties = false

[git]
roots = ["/w", "/x"]
exclude = []
"""
    )

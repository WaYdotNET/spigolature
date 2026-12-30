"""The guided setup, with the keys of a false user."""

import contextlib
import json
from importlib.resources import files
from pathlib import Path

import pytest
from conftest import Repo
from factories import ITALIAN

from spigolature import config, obsidian, setup, terminal
from spigolature.cli import main
from spigolature.errors import UserError
from spigolature.terminal import Option

UP, DOWN, SPACE, ENTER = "\x1b[A", "\x1b[B", " ", "\n"


@pytest.fixture
def user(monkeypatch):
    """Return a function that gives the keys and the texts of the user."""

    def answer(keys=(), texts=()):
        pressed, written = iter(keys), iter(texts)
        monkeypatch.setattr(terminal, "read_key", lambda: next(pressed))
        monkeypatch.setattr(terminal, "raw_mode", contextlib.nullcontext)
        monkeypatch.setattr(terminal, "is_terminal", lambda: True)
        monkeypatch.setattr("builtins.input", lambda question: next(written))

    return answer


# ---------------------------------------------------------------- lists


@pytest.mark.parametrize(
    ("keys", "names"),
    [
        ([ENTER], ["b"]),
        ([SPACE, ENTER], ["a", "b"]),
        ([DOWN, SPACE, ENTER], []),
        ([UP, SPACE, ENTER], ["b", "c"]),
        ([DOWN, DOWN, DOWN, SPACE, ENTER], ["a", "b"]),
    ],
)
def test_the_space_bar_turns_a_line_on_and_off(user, keys, names):
    user(keys)

    assert terminal.choose_many([Option("a", "A"), Option("b", "B", on=True), Option("c", "C")]) == names


def test_escape_stops_the_question(user):
    user(["\x1b"])

    with pytest.raises(terminal.Stopped):
        terminal.choose_many([Option("a", "A")])


# ---------------------------------------------------------------- Obsidian


def write_json(path, data):
    """Write a settings file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data))


def test_the_style_goes_on_and_the_other_snippets_stay(vault):
    write_json(vault / ".obsidian/appearance.json", {"theme": "x", "enabledCssSnippets": ["mine"]})

    assert (obsidian.install_style(vault), obsidian.install_style(vault)) == (True, False)
    found = obsidian.read_json(vault / ".obsidian/appearance.json")
    assert found == {"theme": "x", "enabledCssSnippets": ["mine", "spigolature"]}


def write_style(vault, text):
    """Write the file of the style, and return its path."""
    path = obsidian.style_path(vault)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def test_the_style_in_the_vault_has_one_comment_and_all_the_rules():
    source = files("spigolature").joinpath("style.css").read_text(encoding="utf-8")

    installed = obsidian.style()

    assert installed.count("/*") == 1
    assert installed.count("{") == source.count("{")
    assert installed.count("}") == source.count("}")


@pytest.mark.parametrize("command", ["run", "render"])
def test_a_scan_updates_the_style_of_an_older_version(command, config_file, vault):
    path = write_style(vault, obsidian.with_mark(".spigo { color: red; }\n"))

    main([command, "--config", str(config_file())])

    assert path.read_text(encoding="utf-8") == obsidian.style()


@pytest.mark.parametrize(
    "text",
    [obsidian.style() + ".mine {}\n", ".mine {}\n", ""],
    ids=["a line more", "another style", "empty"],
)
def test_a_style_that_the_user_changed_stays(text, vault):
    path = write_style(vault, text)

    assert obsidian.update_style(vault) is False
    assert path.read_text(encoding="utf-8") == text


def test_a_style_that_the_user_deleted_does_not_come_back(vault):
    assert obsidian.update_style(vault) is False
    assert not obsidian.style_path(vault).exists()


def test_the_places_of_the_notes_come_from_the_plugins(vault):
    write_json(vault / ".obsidian/daily-notes.json", {"folder": "Diary"})
    weekly = {"enabled": True, "format": "", "folder": "Weeks", "template": "T/Week"}
    write_json(vault / ".obsidian/plugins/periodic-notes/data.json", {"weekly": weekly, "monthly": {"enabled": False}})

    assert obsidian.note_places(vault) == {
        "daily": {"folder": "Diary", "format": "YYYY-MM-DD", "template": ""},
        "weekly": {"folder": "Weeks", "format": "gggg-[W]ww", "template": "T/Week"},
    }


def test_the_board_goes_after_the_properties_of_a_template():
    assert setup.with_embed("---\na: 1\n---\n\n# Day\n", "![[x]]") == "---\na: 1\n---\n![[x]]\n\n# Day\n"
    assert setup.with_embed("# Day\n", "![[x]]") == "![[x]]\n\n# Day\n"


# ---------------------------------------------------------------- the whole setup


@pytest.fixture
def template(vault):
    """Return the template of the daily notes."""
    write_json(vault / ".obsidian/daily-notes.json", {"folder": "Diary", "template": "T/Day"})
    path = vault / "T/Day.md"
    path.parent.mkdir()
    path.write_text("# My day\n")
    return path


def questions(works, *last):
    """Return the texts of the user: folders, exclusions, address, then the last answers."""
    return [str(works), "*/test/*", "ada@example.com", *last]


LISTS = [ENTER, ENTER, ENTER, ENTER]


def test_the_setup_writes_a_config_that_works(user, vault, works, template, tmp_path):
    user(LISTS, [str(vault), *questions(works, "sì", "sì", "sì")])
    path = tmp_path / "new/config.toml"

    assert setup.run(path, ITALIAN)

    found = config.load(path)
    assert (found.vault, found.git.authors, found.git.exclude) == (vault, ("ada@example.com",), ("*/test/*",))
    assert (found.languages, found.boxes) == (("it", "en"), tuple(config.ESSENTIAL))
    assert (str(found.refresh.daily), found.refresh.hooks) == ("08:30:00", ())
    assert found.notes["daily"].folder == "Diary"
    assert obsidian.is_style_on(vault)
    assert template.read_text() == "![[Spigolature/boards/daily/{{date:YYYY-MM-DD}}]]\n\n# My day\n"


def test_the_setup_asks_which_repositories_are_for_work(user, vault, works, tmp_path):
    for name, owner in (("company/api", "Acme"), ("company/web", "Acme"), ("mine/site", "ada")):
        repo = Repo(works / name)
        repo.git("remote", "add", "origin", f"git@github.com:{owner}/{name.partition('/')[2]}.git")
    work, personal = [SPACE, ENTER], [ENTER]
    user([ENTER, *work, *personal, *LISTS[1:]], [str(vault), *questions(works, "sì", "no")])
    path = tmp_path / "config.toml"

    assert setup.run(path, ITALIAN)

    found = config.load(path)
    assert found.groups == {"Lavoro": ("company", "acme", "cards"), "Progetti personali": ("mine", "ada", "*")}
    assert found.opens == "Lavoro"


def test_with_no_work_there_are_no_groups(user, vault, works, tmp_path):
    Repo(works / "mine/site")
    user([ENTER, ENTER, *LISTS[1:]], [str(vault), *questions(works, "sì", "no")])

    assert setup.run(tmp_path / "config.toml", ITALIAN)

    assert config.load(tmp_path / "config.toml").groups == {}


def test_a_no_changes_nothing(user, vault, works, template, tmp_path):
    before = {path: path.read_bytes() for path in vault.rglob("*") if path.is_file()}
    user(LISTS, [str(vault), *questions(works, "no")])

    assert not setup.run(tmp_path / "config.toml", ITALIAN)

    assert not (tmp_path / "config.toml").exists()
    assert {path: path.read_bytes() for path in vault.rglob("*") if path.is_file()} == before


def test_the_setup_needs_a_terminal(tmp_path, monkeypatch):
    monkeypatch.setattr(terminal, "is_terminal", lambda: False)

    with pytest.raises(UserError, match="init_no_terminal"):
        setup.run(tmp_path / "config.toml", ITALIAN)


def test_the_time_zone_of_the_computer_is_valid():
    assert config.zone(setup.system_zone())


# ---------------------------------------------------------------- sources


def sources(path, *args):
    """Run the command for the sources."""
    return main(["sources", *args, "--config", str(path)])


def test_a_source_goes_on_and_off(config_file, capsys):
    path = config_file()

    sources(path, "on", "github")
    sources(path, "on", "omp")
    sources(path, "on", "claude")
    sources(path, "off", "omp")

    found = config.load(path)
    assert (found.github, found.agents) == (True, ("claude",))
    assert "[x] GitHub" in capsys.readouterr().out


def test_a_source_that_misses_its_settings_does_not_break_the_config(config_file, capsys):
    path = config_file()
    before = path.read_text()

    assert sources(path, "on", "jira") == 1
    assert "jira.site" in capsys.readouterr().err
    assert path.read_text() == before
    assert [file.name for file in path.parent.glob(".config*")] == []


def test_the_data_of_a_source_that_is_on_stays(config_file, capsys):
    assert sources(config_file(), "forget", "git") == 1
    assert "è accesa" in capsys.readouterr().err


def test_forget_deletes_only_the_data_of_one_source(user, config_file, vault):
    from factories import DATE, make_commit, make_request, make_session

    from spigolature import store
    from spigolature.days import Card, Day

    gitlab = make_request(2, "opened", repo="team/lab/-/merge_requests/x")
    cards = (Card("A-1", url="https://x.atlassian.net/A-1"), Card("B-1", url="https://linear.app/x/B-1"))
    day = Day(
        DATE,
        (make_commit(),),
        (make_request(1, "opened"), gitlab),
        cards,
        (make_session(),),
        done=("github", "github:2"),
    )
    store.save(vault / "Spigolature", day)
    user(texts=["sì", "sì"])

    sources(config_file(), "forget", "github")
    sources(config_file(), "forget", "linear")

    found = store.load(vault / "Spigolature", DATE)
    assert (found.requests, found.cards, found.done) == ((gitlab,), cards[:1], ())
    assert (len(found.commits), len(found.sessions)) == (1, 1)


def test_the_vaults_of_obsidian(monkeypatch, vault):
    monkeypatch.setattr("sys.platform", "darwin")
    known = {"a": {"path": str(vault), "ts": 1}, "b": {"path": "/no/such", "ts": 2}}
    write_json(Path.home() / "Library/Application Support/obsidian/obsidian.json", {"vaults": known})

    assert obsidian.vaults() == [vault]

import datetime as dt
import json

import pytest
from conftest import Repo

from spigolature import config, scan
from spigolature.errors import UserError

TODAY = dt.date(2026, 3, 10)


@pytest.fixture
def run(config_file):
    """Return a function that runs a scan on a fixed day."""
    return lambda today=TODAY: scan.run(config.load(config_file()), today)


def saved_subjects(vault, day="2026-03-10"):
    """Return the subjects in a day file."""
    record = json.loads((vault / f"Spigolature/data/2026/{day}.json").read_text())
    return [commit["subject"] for commit in record["commits"]]


def write_day_file(vault, content):
    """Write the data file of the last day by hand."""
    path = vault / "Spigolature/data/2026/2026-03-10.json"
    path.parent.mkdir(parents=True)
    path.write_text(content)
    return path


def test_a_run_writes_the_data_and_the_board_of_the_last_seven_days(run, vault):
    report = run()

    days = [f"2026-03-{number:02}" for number in range(4, 11)]
    assert report.files == 14
    assert sorted(path.stem for path in vault.rglob("*.json")) == days
    assert sorted(path.stem for path in vault.rglob("*.md")) == days


def test_the_data_file_of_a_day(run, works, vault):
    sha = Repo(works / "app").commit("first", "2026-03-04T08:00:00+00:00")

    run()

    assert json.loads((vault / "Spigolature/data/2026/2026-03-04.json").read_text()) == {
        "version": 1,
        "date": "2026-03-04",
        "done": [],
        "failed": [],
        "commits": [{"repo": "app", "time": "2026-03-04T09:00:00+01:00", "sha": sha, "subject": "first"}],
        "requests": [],
    }


def test_a_second_run_with_no_news_writes_nothing(run, works):
    Repo(works / "app").commit("one", "2026-03-10T08:00:00+00:00")
    run()

    assert run().files == 0


def test_a_commit_of_a_deleted_branch_stays(run, works, vault):
    repo = Repo(works / "app")
    repo.commit("on main", "2026-03-10T08:00:00+00:00")
    repo.branch("side", "on side", "2026-03-10T09:00:00+00:00")
    run()
    repo.git("branch", "-q", "-D", "side")
    repo.commit("later", "2026-03-10T10:00:00+00:00")

    run()

    assert saved_subjects(vault) == ["on main", "on side", "later"]


def test_an_amend_between_two_runs_replaces_the_commit(run, works, vault):
    repo = Repo(works / "app")
    repo.commit("with a typo", "2026-03-10T08:00:00+00:00")
    run()
    repo.amend("correct", "2026-03-10T08:00:00+00:00")

    run()

    assert saved_subjects(vault) == ["correct"]


def test_an_amend_does_not_touch_another_commit_of_the_same_second(run, works, vault):
    repo = Repo(works / "app")
    repo.commit("a stays", "2026-03-10T08:00:00+00:00")
    repo.commit("with a typo", "2026-03-10T08:00:00+00:00")
    run()
    repo.amend("correct", "2026-03-10T08:00:00+00:00")

    run()

    assert saved_subjects(vault) == ["a stays", "correct"]


def test_a_repository_that_moves_does_not_double_its_commits(run, works, vault):
    Repo(works / "old").commit("one", "2026-03-10T08:00:00+00:00")
    run()
    (works / "old").rename(works / "new")

    run()

    assert saved_subjects(vault) == ["one"]


@pytest.mark.parametrize(("content", "problem"), [
    ("{", "data_not_valid"),
    ("[]", "data_not_valid"),
    ('{"version": 1}', "data_not_valid"),
    ('{"version": 2, "items": []}', "data_too_new"),
])
def test_a_data_file_with_a_problem_stops_before_the_first_write(run, vault, content, problem):
    path = write_day_file(vault, content)

    with pytest.raises(UserError, match=problem):
        run()

    assert list(vault.rglob("*.*")) == [path]
    assert path.read_text() == content


def test_the_run_never_changes_the_other_notes(run, works, vault):
    Repo(works / "app").commit("one", "2026-03-10T08:00:00+00:00")
    (vault / "note.md").write_text("my text")

    run()

    assert (vault / "note.md").read_text() == "my text"
    assert {path.name for path in vault.iterdir()} == {"note.md", "Spigolature"}

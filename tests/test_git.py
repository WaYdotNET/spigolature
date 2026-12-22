import pytest
from conftest import ME, Repo
from factories import make_config, make_scope

from spigolature.config import GitConfig
from spigolature.sources import git


def collect(root, *dates, exclude=(), authors=(ME,)):
    """Scan some days."""
    settings = make_config(git=GitConfig((root,), authors, exclude))
    return git.collect(make_scope(settings, *dates))


def subjects(root, *dates, **changes):
    """Scan some days and return the subjects of each one."""
    found = collect(root, *dates, **changes).records["commits"]
    return [[commit.subject for day, commit in found if day.isoformat() == date] for date in dates]


def test_a_day_starts_at_local_midnight(works):
    repo = Repo(works / "app")
    repo.commit("before midnight", "2026-03-09T22:59:59+00:00")
    repo.commit("at midnight", "2026-03-09T23:00:00+00:00")
    repo.commit("last second", "2026-03-10T22:59:59+00:00")
    repo.commit("next day", "2026-03-10T23:00:00+00:00")

    assert subjects(works, "2026-03-10", "2026-03-11") == [["last second", "at midnight"], ["next day"]]


def test_the_day_of_the_spring_time_change_has_23_hours(works):
    repo = Repo(works / "app")
    repo.commit("first second", "2026-03-28T23:00:00+00:00")
    repo.commit("last second", "2026-03-29T21:59:59+00:00")
    repo.commit("next day", "2026-03-29T22:00:00+00:00")

    assert subjects(works, "2026-03-29", "2026-03-30") == [["last second", "first second"], ["next day"]]


def test_two_commits_in_the_hour_that_repeats_in_autumn_are_two(works):
    repo = Repo(works / "app")
    repo.commit("summer 02:30", "2026-10-25T00:30:00+00:00")
    repo.commit("winter 02:30", "2026-10-25T01:30:00+00:00")

    assert subjects(works, "2026-10-25") == [["winter 02:30", "summer 02:30"]]


def test_every_branch_counts_but_not_the_stash_and_the_notes(works):
    repo = Repo(works / "app")
    repo.commit("on main", "2026-03-10T08:00:00+00:00")
    repo.branch("side", "on side", "2026-03-10T09:00:00+00:00")
    repo.git("notes", "add", "-m", "a note")
    repo.stash()

    assert subjects(works, "2026-03-10") == [["on side", "on main"]]


def test_a_rebased_copy_of_a_commit_counts_once(works):
    repo = Repo(works / "app")
    repo.commit("one", "2026-03-10T08:00:00+00:00")
    repo.git("branch", "copy")
    repo.amend("one", "2026-03-10T08:00:00+00:00")

    assert subjects(works, "2026-03-10") == [["one"]]


def test_two_commits_in_the_same_second_are_two(works):
    repo = Repo(works / "app")
    repo.commit("one", "2026-03-10T08:00:00+00:00")
    repo.commit("two", "2026-03-10T08:00:00+00:00")

    assert subjects(works, "2026-03-10") == [["two", "one"]]


def test_only_the_exact_address_of_the_user_counts(works):
    repo = Repo(works / "app")
    repo.commit("mine", "2026-03-10T08:00:00+00:00", email="Ada@Example.com")
    repo.commit("of another person", "2026-03-10T09:00:00+00:00", email=f"not{ME}")

    assert subjects(works, "2026-03-10") == [["mine"]]


def test_two_addresses_of_the_user_both_count(works):
    repo = Repo(works / "app")
    repo.commit("work", "2026-03-10T08:00:00+00:00")
    repo.commit("home", "2026-03-10T09:00:00+00:00", email="ada@home.example")

    assert subjects(works, "2026-03-10", authors=(ME, "ada@home.example")) == [["home", "work"]]


@pytest.mark.parametrize("pattern", ["*/test/*", "*/test"])
def test_an_excluded_folder_is_not_read(works, pattern):
    Repo(works / "test/toy").commit("toy", "2026-03-10T08:00:00+00:00")
    Repo(works / "team/app").commit("real", "2026-03-10T09:00:00+00:00")

    assert subjects(works, "2026-03-10", exclude=(pattern,)) == [["real"]]


def test_a_clone_does_not_double_the_commits(works):
    repo = Repo(works / "a")
    repo.commit("shared", "2026-03-10T08:00:00+00:00")
    repo.git("clone", "-q", str(repo.path), str(works / "b"))

    assert subjects(works, "2026-03-10") == [["shared"]]


def test_a_worktree_is_not_a_second_repository(works):
    repo = Repo(works / "app")
    repo.commit("one", "2026-03-10T08:00:00+00:00")
    repo.git("worktree", "add", "-q", "--detach", str(works / "app-side"))

    assert git.find_repos(GitConfig((works,), (ME,), ())) == {"app": works / "app"}


def test_the_same_path_in_two_roots_gives_two_names(tmp_path):
    Repo(tmp_path / "work/dotfiles")
    Repo(tmp_path / "home/personal/dotfiles")
    roots = (tmp_path / "work", tmp_path / "home/personal")

    assert set(git.find_repos(GitConfig(roots, (ME,), ()))) == {"dotfiles", "personal/dotfiles"}


def test_a_scan_that_a_git_hook_starts_reads_the_right_repository(works, monkeypatch):
    Repo(works / "app").commit("right", "2026-03-10T08:00:00+00:00")
    Repo(works / "hook").commit("wrong", "2026-03-10T09:00:00+00:00")
    monkeypatch.setenv("GIT_DIR", str(works / "hook/.git"))

    assert sorted(*subjects(works, "2026-03-10")) == ["right", "wrong"]


def test_a_subject_with_a_strange_line_separator_stays_in_one_piece(works):
    Repo(works / "app").commit("one\u2028two\x0cthree", "2026-03-10T08:00:00+00:00")

    assert subjects(works, "2026-03-10") == [["one\u2028two\x0cthree"]]


@pytest.mark.parametrize(
    "url",
    [
        "git@github.com:Team/Shop.git",
        "https://github.com/Team/Shop",
        "https://github.com/Team/Shop.git/",
        "ssh://git@github.com/Team/Shop.git",
    ],
)
def test_the_address_of_a_repository_gives_its_name(works, url):
    Repo(works / "me/shop-copy").git("remote", "add", "origin", url)

    assert git.remotes(GitConfig((works,), (ME,), ())) == {"team/shop": "me/shop-copy"}


def test_a_repository_that_git_cannot_read_gives_a_warning(works):
    Repo(works / "good").commit("good", "2026-03-10T08:00:00+00:00")
    (works / "broken/.git").mkdir(parents=True)

    assert collect(works, "2026-03-10").warnings == [("git_repo_failed", {"path": works / "broken"})]
    assert subjects(works, "2026-03-10") == [["good"]]


def test_a_repository_with_no_commit_is_not_a_problem(works):
    Repo(works / "empty")

    assert collect(works, "2026-03-10").warnings == []

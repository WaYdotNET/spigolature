import subprocess
import sys
from pathlib import Path

import pytest
from conftest import Repo

SCRIPT = Path(__file__).parents[1] / "scripts/check_private_terms.py"


@pytest.fixture
def check(tmp_path, monkeypatch):
    """Return a repository and a function that checks it with one private term."""
    monkeypatch.setenv("PRIVATE_TERMS", "Acme\n\nart-")
    repo = Repo(tmp_path / "repo")
    repo.commit("start", "2026-03-10T08:00:00+00:00")
    return repo, lambda: subprocess.run([sys.executable, SCRIPT], cwd=repo.path, capture_output=True, text=True)


def test_a_clean_repository_passes(check):
    repo, run = check
    (repo.path / "notes.md").write_text("a chart-like start-up")

    assert (run().returncode, run().stdout) == (0, "private terms: ok (2 terms)\n")


def test_a_term_in_a_new_file_fails_and_does_not_show(check):
    repo, run = check
    (repo.path / "notes.md").write_text("one\nhttps://ACME.example")

    assert (run().returncode, run().stdout) == (1, "private term in notes.md:2\n")


def test_a_term_in_a_commit_message_fails(check):
    repo, run = check
    sha = repo.commit("fix ART-12", "2026-03-10T09:00:00+00:00")

    assert (run().returncode, run().stdout) == (1, f"private term in the message of commit {sha[:7]}\n")


def test_no_list_is_a_failure(check, monkeypatch):
    _, run = check
    monkeypatch.delenv("PRIVATE_TERMS")

    assert run().returncode == 1

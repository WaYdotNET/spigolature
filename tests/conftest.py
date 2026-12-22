"""Shared parts of the tests: no network, false repositories and a false vault."""

import json
import os
import socket
import subprocess
from pathlib import Path

import pytest

ME = "ada@example.com"
NOW = "2026-03-10T18:00:00+01:00"


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    """Stop a test that opens a connection."""

    def refuse(*_):
        raise AssertionError("a test used the network")

    monkeypatch.setattr(socket.socket, "connect", refuse)


@pytest.fixture(autouse=True)
def no_git_settings(monkeypatch, tmp_path):
    """Hide the git config of the computer, and its home."""
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.delenv("XDG_CACHE_HOME", raising=False)
    monkeypatch.setattr("spigolature.sources.github.PAUSE", 0)
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")


class Repo:
    """A real git repository in a temporary folder."""

    def __init__(self, path: Path) -> None:
        self.path = path
        path.mkdir(parents=True)
        self.git("init", "-q", "-b", "main")

    def git(self, *args: str, when: str = "2026-03-10T12:00:00+00:00", email: str = ME) -> str:
        """Run git at a fixed time."""
        person = {
            f"GIT_{role}_{key}": value
            for role in ("AUTHOR", "COMMITTER")
            for key, value in (("NAME", "Ada"), ("EMAIL", email), ("DATE", when))
        }
        result = subprocess.run(
            ["git", *args], cwd=self.path, env={**os.environ, **person}, check=True, capture_output=True, text=True
        )
        return result.stdout.strip()

    def commit(self, subject: str, when: str, email: str = ME) -> str:
        """Make an empty commit and return its sha."""
        self.git("commit", "-q", "--allow-empty", "-m", subject, when=when, email=email)
        return self.git("rev-parse", "HEAD")

    def branch(self, name: str, subject: str, when: str) -> None:
        """Make one commit on a new branch, then go back to main."""
        self.git("checkout", "-q", "-b", name)
        self.commit(subject, when)
        self.git("checkout", "-q", "main")

    def stash(self) -> None:
        """Put a new file in the stash."""
        (self.path / "file").write_text("x")
        self.git("add", "file")
        self.git("stash", "push", "-q")

    def amend(self, subject: str, author_time: str) -> None:
        """Rewrite the last commit later, with the same author time."""
        self.git(
            "commit",
            "-q",
            "--amend",
            "--allow-empty",
            f"--date={author_time}",
            "-m",
            subject,
            when="2026-03-10T15:00:00+00:00",
        )


class FakeGitHub:
    """A `gh` command that gives saved answers and writes down each call."""

    SCRIPT = """#!/bin/sh
cd "$(dirname "$0")"
echo "$*" | tr '\\n' ' ' >> calls; echo >> calls
case "$*" in
  *user-review-requested*) name=asked-user;;
  *review-requested*) name=asked;;
  *is:open*archived*) name=open;;
  *reviewed-by*) name=reviews;;
  *) name=own;;
esac
case "$*" in *after=*) name="$name-2";; esac
if [ -f "$name.error" ]; then cat "$name.error" >&2; fi
cat "$name.json"
[ ! -f "$name.error" ]
"""

    def __init__(self, folder: Path) -> None:
        self.folder = folder
        folder.mkdir()
        (folder / "gh").write_text(self.SCRIPT)
        (folder / "gh").chmod(0o755)
        for name in ("own", "reviews", "open", "asked", "asked-user"):
            self.answer(name, [])

    def answer(self, name: str, nodes: list[dict], more: bool = False) -> None:
        """Save one page of a search."""
        info = {"hasNextPage": more, "endCursor": "next-page" if more else None}
        data = {"viewer": {"login": "ada"}, "search": {"pageInfo": info, "nodes": nodes}}
        (self.folder / f"{name}.json").write_text(json.dumps({"data": data}))

    def fail(self, name: str, reason: str) -> None:
        """Make a search fail. The answer stays, as in a partial answer of GitHub."""
        (self.folder / f"{name}.error").write_text(reason)

    def repair(self) -> None:
        """Remove the failures."""
        for path in self.folder.glob("*.error"):
            path.unlink()

    def calls(self) -> list[str]:
        """Return the calls."""
        path = self.folder / "calls"
        return path.read_text().splitlines() if path.exists() else []


@pytest.fixture(autouse=True)
def github(monkeypatch, tmp_path):
    """Put the false `gh` before the real one, in every test."""
    fake = FakeGitHub(tmp_path / "bin")
    monkeypatch.setenv("PATH", f"{fake.folder}{os.pathsep}{os.environ['PATH']}")
    return fake


@pytest.fixture
def works(tmp_path):
    """Return the folder of the repositories."""
    path = tmp_path / "works"
    path.mkdir()
    return path


@pytest.fixture
def vault(tmp_path):
    """Return the folder of the vault."""
    path = tmp_path / "vault"
    path.mkdir()
    return path


@pytest.fixture
def config_file(tmp_path, works, vault):
    """Return a function that writes a config file, with some lines replaced."""

    def write(**changes: str) -> Path:
        top = {"vault": f'"{vault}"', "languages": '["it", "en"]', "timezone": '"Europe/Rome"'}
        git = {"roots": f'["{works}"]', "authors": f'["{ME}"]', "exclude": "[]"}
        top_lines = [f"{key} = {changes.get(key, value)}" for key, value in top.items()]
        git_lines = [f"{key} = {changes.get(key, value)}" for key, value in git.items()]
        path = tmp_path / "config.toml"
        lines = [changes.get("extra", ""), *top_lines, "[git]", *git_lines, changes.get("after", "")]
        path.write_text("\n".join(lines))
        return path

    return write

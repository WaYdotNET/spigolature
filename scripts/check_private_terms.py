"""Stop when a file, a file name or a commit message contains a private term.

The terms are in the variable PRIVATE_TERMS or in the file `private-terms.txt`, which git ignores: one term for each
line. The output never shows a term, because the logs of the CI can be public.
"""

import os
import re
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path

LOCAL = Path("private-terms.txt")


def terms() -> list[str]:
    """Return the private terms."""
    text = os.environ.get("PRIVATE_TERMS") or (LOCAL.read_text(encoding="utf-8") if LOCAL.exists() else "")
    return [line.strip() for line in text.splitlines() if line.strip()]


def pattern(words: list[str]) -> re.Pattern[str]:
    """Match a term at the start of a word, in upper or lower case."""
    return re.compile(r"(?<![a-z0-9])(?:" + "|".join(map(re.escape, words)) + ")", re.IGNORECASE)


def git(*args: str) -> list[str]:
    """Return the parts of an answer of git that a zero byte separates."""
    output = subprocess.run(["git", *args], capture_output=True, check=True).stdout.decode("utf-8", errors="replace")
    return [part for part in output.split("\0") if part.strip()]


def in_files(private: re.Pattern[str]) -> Iterator[str]:
    """Return the places in the files of the repository, also the new ones that git does not ignore."""
    for name in git("ls-files", "-z", "--cached", "--others", "--exclude-standard"):
        if private.search(name):
            yield "a file name"
        lines = Path(name).read_bytes().decode("utf-8", errors="replace").splitlines() if Path(name).is_file() else []
        yield from (f"{name}:{number}" for number, line in enumerate(lines, 1) if private.search(line))


def in_messages(private: re.Pattern[str]) -> Iterator[str]:
    """Return the commits with a private term in their message."""
    for entry in git("log", "-z", "--format=%h %B"):
        sha, _, message = entry.partition(" ")
        if private.search(message):
            yield f"the message of commit {sha}"


def main() -> int:
    """Check everything and print only the places."""
    words = terms()
    if not words:
        print(f"private terms: no list. Set PRIVATE_TERMS or write {LOCAL}")
        return 1
    private = pattern(words)
    places = [*in_files(private), *in_messages(private)]
    print("\n".join(f"private term in {place}" for place in places) or f"private terms: ok ({len(words)} terms)")
    return bool(places)


if __name__ == "__main__":
    sys.exit(main())

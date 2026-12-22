"""Write files only when they change."""

import os
from pathlib import Path


def replace(path: Path, content: bytes) -> None:
    """Write a file in one step, so a run that stops leaves the old content."""
    path.parent.mkdir(parents=True, exist_ok=True)
    # The name starts with a dot, so Obsidian and its sync ignore the file before it is complete.
    draft = path.with_name(f".{path.name}.tmp")
    draft.write_bytes(content)
    os.replace(draft, path)


def write_changed(path: Path, text: str) -> bool:
    """Write a file when its content is new, and tell if it did."""
    # A link stays a link: the change goes in the file that it points to.
    path, content = path.resolve(), text.encode("utf-8")
    changed = not path.exists() or path.read_bytes() != content
    if changed:
        replace(path, content)
    return changed

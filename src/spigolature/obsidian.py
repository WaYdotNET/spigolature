"""What Obsidian knows: its vaults, its style snippets and the places of the periodic notes."""

import json
import os
import re
import sys
from hashlib import sha256
from importlib.resources import files
from pathlib import Path

from spigolature import periods
from spigolature.files import write_changed

STYLE = "spigolature"
COMMENT = re.compile(r" */\*.*?\*/\n?", re.DOTALL)
# The styles of the versions from 0.1.0 to 0.2.1, which have no mark.
STYLES_WITH_NO_MARK = {
    "ef15e8f65b586facd5cb3c62ca3dc1f6dd59fae43a7311875863edb133a4df6d",
    "8878318e1564e9dcd6005f6ee33639126125edc0de0ade642a784bca6a0cb624",
    "c8c8f24074bd60e78d1540e295859fd4da6285e4bdfc38d64ca27f7672552c9a",
}


def read_json(path: Path) -> dict:
    """Read a settings file. A missing or strange one is empty."""
    try:
        found = json.loads(path.read_text(encoding="utf-8"))
    except OSError, ValueError:
        return {}
    return found if isinstance(found, dict) else {}


def settings_folder() -> Path:
    """Return the folder of the settings of Obsidian itself."""
    if sys.platform == "darwin":
        return Path.home() / "Library/Application Support/obsidian"
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "obsidian"


def vaults() -> list[Path]:
    """Return the vaults of this computer, the last one that the user opened first."""
    known = read_json(settings_folder() / "obsidian.json").get("vaults", {}).values()
    paths = [Path(vault["path"]) for vault in sorted(known, key=lambda vault: -vault.get("ts", 0))]
    return [path for path in paths if path.is_dir()]


# ---------------------------------------------------------------- style


def style_path(vault: Path) -> Path:
    """Return the snippet of the boards."""
    return vault / ".obsidian/snippets" / f"{STYLE}.css"


def with_mark(css: str) -> str:
    """Return a style after a line with its checksum, which tells later if the user changed the file."""
    return f"/* An upgrade replaces this file, but not when you change it. {sha256(css.encode()).hexdigest()} */\n{css}"


def without_comments(css: str) -> str:
    """Return the rules of a style."""
    return COMMENT.sub("", css)


def style() -> str:
    """Return the style of this version. The comments stay in the package, because the vault does not need them."""
    css = files("spigolature").joinpath("style.css").read_text(encoding="utf-8")
    return with_mark(without_comments(css))


def is_changed_by_user(content: bytes) -> bool:
    """Tell if a style is not the one that some version wrote."""
    text = content.decode("utf-8", errors="replace")
    _, _, css = text.partition("\n")
    return text != with_mark(css) and sha256(content).hexdigest() not in STYLES_WITH_NO_MARK


def is_style_on(vault: Path) -> bool:
    """Tell if Obsidian uses the snippet."""
    return STYLE in read_json(vault / ".obsidian/appearance.json").get("enabledCssSnippets", [])


def install_style(vault: Path) -> bool:
    """Write the snippet and turn it on, and tell if something changed."""
    changed = write_changed(style_path(vault), style())
    if is_style_on(vault):
        return changed
    path = vault / ".obsidian/appearance.json"
    settings = read_json(path)
    settings["enabledCssSnippets"] = [*settings.get("enabledCssSnippets", []), STYLE]
    return write_changed(path, json.dumps(settings, indent=2, ensure_ascii=False))


def update_style(vault: Path) -> bool:
    """Write the style of this version over an older one, and tell if it did. One that the user changed stays."""
    path = style_path(vault)
    if not path.is_file() or is_changed_by_user(path.read_bytes()):
        return False
    return write_changed(path, style())


# ---------------------------------------------------------------- periodic notes


def plugin_notes(vault: Path) -> dict[str, dict]:
    """Return the notes that the plugin Periodic Notes makes."""
    settings = read_json(vault / ".obsidian/plugins/periodic-notes/data.json")
    return {kind: settings[kind] for kind in periods.KINDS if settings.get(kind, {}).get("enabled")}


def note_places(vault: Path) -> dict[str, dict[str, str]]:
    """Return the folder, the format and the template of each kind of note, from the plugins that the user has."""
    core = read_json(vault / ".obsidian/daily-notes.json")
    found = {periods.DAILY: core} if core else {}
    return {kind: place(kind, values) for kind, values in {**found, **plugin_notes(vault)}.items()}


DEFAULT_FORMATS = {
    periods.DAILY: "YYYY-MM-DD",
    periods.WEEKLY: "gggg-[W]ww",
    periods.MONTHLY: "YYYY-MM",
    periods.QUARTERLY: "YYYY-[Q]Q",
    periods.YEARLY: "YYYY",
}


def place(kind: str, values: dict) -> dict[str, str]:
    """Return the settings of a note. Obsidian leaves out a format that is the default one."""
    return {
        "folder": values.get("folder") or "",
        "format": values.get("format") or DEFAULT_FORMATS[kind],
        "template": values.get("template") or "",
    }


def embed(kind: str) -> str:
    """Return the line that shows the board of a period. Obsidian writes the date when it makes the note."""
    return f"![[Spigolature/boards/{kind}/{{{{date:{DEFAULT_FORMATS[kind]}}}}}]]"

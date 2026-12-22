"""The hooks of the coding agents: a live run after each answer. The agent does not wait for it."""

import json
import shlex
from pathlib import Path

from spigolature.errors import UserError
from spigolature.files import write_changed
from spigolature.triggers.jobs import program

MARK = "-m spigolature run"
TIMEOUT = 10
OMP_CODE = """import { spawn } from "node:child_process";

/** Refreshes the Obsidian boards after an answer. `spigolature apply` writes this file from its config. */
export default function (pi: { on(event: "agent_end", handler: () => void): void }): void {
	const [program, ...args] = %s;
	pi.on("agent_end", () => {
		const child = spawn(program, args, { detached: true, stdio: "ignore" });
		child.on("error", () => {});
		child.unref();
	});
}
"""


def claude_path() -> Path:
    """Return the settings of Claude Code."""
    return Path.home() / ".claude/settings.json"


def omp_path() -> Path:
    """Return the extension of omp."""
    return Path.home() / ".omp/agent/extensions/spigolature.ts"


def command(path: Path, agent: str) -> tuple[str, ...]:
    """Return the command of a hook."""
    return program(path, "run", "--live", "--detach", "--by", agent)


# ---------------------------------------------------------------- Claude Code


def read_claude() -> dict:
    """Read the settings of Claude Code."""
    path = claude_path()
    try:
        return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    except ValueError:
        raise UserError("settings_not_valid", path=path) from None


def is_ours(group: dict) -> bool:
    """Tell if a group of hooks is the one of this program."""
    return any(MARK in hook.get("command", "") for hook in group.get("hooks", ()))


def stop_groups(settings: dict, line: str | None) -> list[dict]:
    """Return the hooks for the end of an answer: the ones of the user, then the one of this program."""
    others = [group for group in settings.get("hooks", {}).get("Stop", []) if not is_ours(group)]
    ours = {"hooks": [{"type": "command", "command": line, "timeout": TIMEOUT}]}
    return [*others, ours] if line else others


def with_hook(settings: dict, line: str | None) -> dict:
    """Return the settings with the hook, or without it. The other hooks stay the same, in their order."""
    hooks = {**settings.get("hooks", {}), "Stop": stop_groups(settings, line)}
    if not hooks["Stop"]:
        del hooks["Stop"]
    return {**settings, "hooks": hooks} if hooks or "hooks" in settings else settings


def set_claude(on: bool, path: Path) -> bool:
    """Add or remove the hook of Claude Code, and tell if it changed."""
    current = read_claude()
    new = with_hook(current, shlex.join(command(path, "claude")) if on else None)
    return new != current and write_changed(claude_path(), json.dumps(new, indent=2, ensure_ascii=False) + "\n")


# ---------------------------------------------------------------- omp


def set_omp(on: bool, path: Path) -> bool:
    """Write or remove the extension of omp, and tell if it changed."""
    if on:
        return write_changed(omp_path(), OMP_CODE % json.dumps(command(path, "omp")))
    was_there = omp_path().exists()
    omp_path().unlink(missing_ok=True)
    return was_there


SETTERS = {"claude": set_claude, "omp": set_omp}


def is_on(agent: str) -> bool:
    """Tell if an agent has the hook."""
    if agent == "omp":
        return omp_path().exists()
    return any(map(is_ours, read_claude().get("hooks", {}).get("Stop", [])))

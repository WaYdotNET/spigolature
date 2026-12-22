"""The tokens of the user, from the environment or from the keychain of the system. They are never in a file."""

import os
import subprocess
import sys

from spigolature.errors import SourceError

COMMANDS = {
    "darwin": ["security", "find-generic-password", "-w", "-s"],
    "linux": ["secret-tool", "lookup", "service"],
}


def from_keychain(service: str) -> str:
    """Return a token of the keychain, or an empty text."""
    try:
        result = subprocess.run([*COMMANDS[sys.platform], service], capture_output=True, text=True, timeout=30)
    except KeyError, OSError, subprocess.TimeoutExpired:
        return ""
    return result.stdout.strip() if result.returncode == 0 else ""


def read(name: str) -> str:
    """Return the token of a tool, for example `jira`."""
    token = os.environ.get(f"SPIGOLATURE_{name.upper()}_TOKEN", "").strip() or from_keychain(f"spigolature-{name}")
    if not token:
        raise SourceError(f"no token: save it with the name spigolature-{name}")
    return token

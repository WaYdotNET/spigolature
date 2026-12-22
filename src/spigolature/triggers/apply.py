"""Make the jobs and the hooks the same as the config."""

import sys
from pathlib import Path
from types import ModuleType

from spigolature.config import AGENTS, Config
from spigolature.triggers import hooks, jobs, launchd, systemd


def system_jobs() -> ModuleType:
    """Return the module for the jobs of this system."""
    return launchd if sys.platform == "darwin" else systemd


def set_job(name: str, job: jobs.Job | None) -> bool:
    """Install or remove a job, and tell if it changed."""
    return system_jobs().install(job) if job else system_jobs().remove(name)


def apply(settings: Config, path: Path) -> dict[str, tuple[bool, bool]]:
    """Return each trigger, with two answers: if it is on, and if it changed."""
    wanted = jobs.wanted(settings, path)
    found = {f"job_{name}": (job is not None, set_job(name, job)) for name, job in wanted.items()}
    for agent in AGENTS:
        on = agent in settings.refresh.hooks
        found[f"hook_{agent}"] = on, hooks.SETTERS[agent](on, path)
    return found


def status() -> dict[str, bool]:
    """Tell which triggers are on in this computer, also when the config says another thing."""
    timers = {f"job_{name}": system_jobs().is_on(name) for name in jobs.NAMES}
    return timers | {f"hook_{agent}": hooks.is_on(agent) for agent in AGENTS}

"""Check that everything that the config asks for works."""

import shutil
from collections.abc import Iterator
from pathlib import Path

from spigolature import http, obsidian, scan, secrets, state, store
from spigolature.config import AGENTS, Config
from spigolature.errors import SourceError, UserError
from spigolature.setup import answer_of
from spigolature.sources import claude, git, linear, omp
from spigolature.sources.jira import Jira
from spigolature.texts import Texts
from spigolature.triggers import apply, jobs

DAY = 24 * 3600

type Check = tuple[bool, str]


def check_style(config: Config, words: Texts) -> Check:
    """Check that the style is there, is the one of this version and is on."""
    path = obsidian.style_path(config.vault)
    is_new = path.exists() and path.read_text(encoding="utf-8") == obsidian.style()
    return is_new and obsidian.is_style_on(config.vault), words.say("doctor_style", path=path.name)


def check_data(config: Config, words: Texts) -> Check:
    """Check that every data file is valid."""
    folder = scan.data_folder(config)
    try:
        days = store.load_all(folder)
    except UserError as error:
        return False, words.say(error.key, **error.values)
    failed = sorted({name for day in days.values() for name in day.failed})
    return not failed, words.say("doctor_data", n=len(days), failed=", ".join(failed) or "–")


def check_git(config: Config, words: Texts) -> Check:
    """Check that there are repositories."""
    number = len(git.find_repos(config.git))
    return number > 0, f"git: {words.count('repos', number)}"


def check_host(program: str, words: Texts) -> Check:
    """Check that the command of a code host is there and has a login."""
    ready = bool(shutil.which(program)) and bool(answer_of(program, "auth", "status"))
    return ready, words.say("doctor_login" if ready else "doctor_no_login", name=program)


def ask_jira(config: Config) -> None:
    """Send one small request to Jira."""
    Jira(config.jira).post("search/jql", {"jql": "assignee = currentUser()", "fields": [], "maxResults": 1})


def ask_linear(_config: Config) -> None:
    """Send one small request to Linear."""
    answer = http.post(linear.URL, {"query": "{ viewer { id } }"}, {"Authorization": secrets.read("linear")})
    if not answer.get("data"):
        raise SourceError("no data")


def check_service(name: str, config: Config, words: Texts) -> Check:
    """Check the token of a card tool."""
    try:
        {"jira": ask_jira, "linear": ask_linear}[name](config)
    except SourceError as error:
        return False, f"{words.say(f'source_{name}')}: {error}"
    return True, words.say("doctor_login", name=words.say(f"source_{name}"))


def check_sessions(name: str, words: Texts) -> Check:
    """Check that an agent has session files."""
    root = {"claude": claude.root, "omp": omp.root}[name]()
    return root.is_dir(), words.say("doctor_sessions", source=words.say(f"source_{name}"), path=root)


def wanted_triggers(config: Config, path: Path) -> dict[str, bool]:
    """Return the jobs and the hooks that the config asks for."""
    timers = {f"job_{name}": job is not None for name, job in jobs.wanted(config, path).items()}
    return timers | {f"hook_{name}": name in config.refresh.hooks for name in AGENTS}


def check_triggers(config: Config, path: Path, words: Texts) -> list[Check]:
    """Check that the jobs and the hooks of this computer are the ones of the config."""
    wanted, found = wanted_triggers(config, path), apply.status()
    states = {name: words.say("state_on" if on else "state_off") for name, on in found.items()}
    return [(found[name] == on, f"{words.say(f'trigger_{name}')}: {states[name]}") for name, on in wanted.items()]


def check_age(words: Texts) -> Check:
    """Check that the last run is not older than a day."""
    age = state.age()
    if age == float("inf"):
        return False, words.say("status_never")
    return age < DAY, words.say("status_age", time=words.duration(age / 3600))


def check_sources(config: Config, words: Texts) -> Iterator[Check]:
    """Check the sources that are on."""
    yield check_git(config, words)
    if config.github:
        yield check_host("gh", words)
    if config.gitlab:
        yield check_host("glab", words)
    for name in ("jira", "linear"):
        if getattr(config, name) is not None:
            yield check_service(name, config, words)
    yield from (check_sessions(name, words) for name in config.agents)


def run(config: Config, path: Path, words: Texts) -> Iterator[Check]:
    """Do every check that the config needs."""
    yield check_style(config, words)
    yield check_data(config, words)
    yield from check_sources(config, words)
    yield from check_triggers(config, path, words)
    yield check_age(words)

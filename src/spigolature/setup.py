"""The guided setup. It shows every change before it writes it, and it reads no source."""

import shutil
import subprocess
from collections import Counter
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

from spigolature import config, obsidian, terminal, toml
from spigolature.config import AGENTS, BOXES, ESSENTIAL
from spigolature.errors import UserError
from spigolature.files import write_changed
from spigolature.groups import CARDS
from spigolature.sources import claude, omp
from spigolature.sources.git import find_repos, remotes, repos_below
from spigolature.terminal import Option
from spigolature.texts import Texts

SERVICES = ("github", "gitlab", "jira", "linear")
SOURCES = ("git", *SERVICES, "claude", "omp", "documents")


def answer_of(*command: str) -> str:
    """Return the answer of a command, or an empty text."""
    try:
        result = subprocess.run(command, capture_output=True, text=True, timeout=30)
    except OSError, subprocess.TimeoutExpired:
        return ""
    return (result.stdout or result.stderr).strip() if result.returncode == 0 else ""


# ---------------------------------------------------------------- what is on this computer


def host_state(program: str, words: Texts) -> tuple[bool, str]:
    """Tell if the command of a code host is ready."""
    if not shutil.which(program):
        return False, words.say("init_no_command", name=program)
    ready = bool(answer_of(program, "auth", "status"))
    return ready, words.say("init_logged_in" if ready else "init_no_login", name=program)


def source_options(words: Texts) -> list[Option]:
    """Return the sources with what this computer has. Only the ones that work now are on."""
    github, gitlab = (host_state(program, words) for program in ("gh", "glab"))
    token = (False, words.say("init_token"))
    sessions = {name: root().is_dir() for name, root in (("claude", claude.root), ("omp", omp.root))}
    agents = {
        name: (found, words.say("init_sessions" if found else "init_no_sessions")) for name, found in sessions.items()
    }
    states = {
        "git": (True, words.say("init_always")),
        "github": github,
        "gitlab": gitlab,
        "jira": token,
        "linear": token,
        **agents,
        "documents": (False, words.say("init_documents")),
    }
    return [Option(name, words.say(f"source_{name}"), note, on) for name, (on, note) in states.items()]


# ---------------------------------------------------------------- questions


class Setup:
    """Ask the questions and keep the values of the config."""

    def __init__(self, words: Texts, say: Callable[[str], None] = print) -> None:
        self.words = words
        self.show = say
        self.values: dict[str, object] = {}

    def title(self, key: str) -> None:
        """Show a question."""
        self.show(f"\n{self.words.say(key)}")

    def ask_vault(self) -> Path:
        """Ask for the vault."""
        self.title("init_vault")
        found = [Option(str(path), path.name, str(path)) for path in obsidian.vaults()]
        other = Option("", self.words.say("init_other"))
        name = terminal.choose_one([*found, other]) if found else ""
        vault = config.folder("vault", name or terminal.text(self.words.say("init_path")))
        self.values["vault"] = str(vault)
        return vault

    def ask_languages(self) -> None:
        """Ask for the language of the boards. The other one is the second choice."""
        self.title("init_language")
        known = {"it": "Italiano", "en": "English"}
        first = terminal.choose_one([Option(name, label) for name, label in known.items()])
        self.values["languages"] = [first, *(name for name in known if name != first)]

    def ask_git(self) -> None:
        """Ask for the folders of the repositories and for the addresses of the user."""
        self.title("init_git")
        roots = terminal.text(self.words.say("init_roots"), "~/works" if Path("~/works").expanduser().is_dir() else "~")
        self.values["git.roots"] = split(roots)
        for root in self.values["git.roots"]:
            number = sum(1 for _ in repos_below(config.folder("git.roots", root), ()))
            self.show(f"  {root}: {self.words.count('repos', number)}")
        self.values["git.exclude"] = split(terminal.text(self.words.say("init_exclude")))
        author = answer_of("git", "config", "--global", "user.email")
        self.values["git.authors"] = split(terminal.text(self.words.say("init_authors"), author))

    def choose_places(self, question: str, owners: dict[str, str], on: bool) -> list[str]:
        """Ask for some folders, and return them with the owner of their repositories on the code host."""
        if not owners:
            return []
        self.title(question)
        options = [Option(name, name, owner and f"GitHub, GitLab: {owner}", on) for name, owner in owners.items()]
        chosen = terminal.choose_many(options)
        return list(dict.fromkeys(text for name in chosen for text in (name, owners[name]) if text))

    def keep_groups(self, work: list[str], personal: list[str]) -> None:
        """Keep the two groups. The cards are for work, and a new repository is personal until the user moves it."""
        names = [self.words.say(key) for key in ("group_work", "group_personal")]
        self.values |= {f"groups.{names[0]}": [*work, CARDS], f"groups.{names[1]}": [*personal, "*"]}
        self.values["report.opens"] = names[0]

    def ask_groups(self) -> None:
        """Ask which repositories are for work, and which are personal. With no work there is nothing to split."""
        owners = main_owners(config.git_config(self.values))
        work = self.choose_places("init_work", owners, on=False)
        if work:
            rest = {name: owner for name, owner in owners.items() if name not in work}
            self.keep_groups(work, self.choose_places("init_personal", rest, on=True))

    def ask_sources(self) -> list[str]:
        """Ask for the sources."""
        self.title("init_sources")
        chosen = terminal.choose_many(source_options(self.words))
        self.values |= {f"{name}.enabled": True for name in SERVICES if name in chosen}
        self.values["ai.sources"] = [name for name in AGENTS if name in chosen]
        return chosen

    def ask_details(self, chosen: list[str]) -> None:
        """Ask for what a source needs."""
        details = {
            "jira": ("jira.site", "jira.email", "jira.team_project"),
            "linear": ("linear.team",),
            "documents": ("documents.folders",),
        }
        for name in chosen:
            for key in details.get(name, ()):
                answer = terminal.text(self.words.say(f"init_{key.replace('.', '_')}"))
                self.values[key] = split(answer) if key == "documents.folders" else answer

    def ask_boxes(self) -> None:
        """Ask for the boxes of the home."""
        self.title("init_boxes")
        options = [Option(name, self.words.say(f"box_{name}"), on=name in ESSENTIAL) for name in BOXES]
        self.values["home.boxes"] = terminal.choose_many(options)

    def ask_triggers(self) -> None:
        """Ask what starts a scan. Nothing starts before the last question."""
        self.title("init_triggers")
        hooks = [Option(name, self.words.say(f"trigger_hook_{name}")) for name in self.values["ai.sources"]]
        chosen = terminal.choose_many([Option("daily", self.words.say("init_daily"), on=True), *hooks])
        self.values["refresh.daily"] = "08:30" if "daily" in chosen else config.OFF
        self.values["refresh.hooks"] = [name for name in AGENTS if name in chosen]

    def read_notes(self, vault: Path) -> None:
        """Take the places of the periodic notes from Obsidian."""
        for kind, place in obsidian.note_places(vault).items():
            self.values[f"notes.{kind}.folder"] = place["folder"]
            self.values[f"notes.{kind}.format"] = place["format"]


def main_owners(git: config.GitConfig) -> dict[str, str]:
    """Return each folder with repositories, and the owner on the code host that most of them have."""
    owners = {name.partition("/")[0]: Counter() for name in sorted(find_repos(git))}
    for remote, name in remotes(git).items():
        owners[name.partition("/")[0]][remote.partition("/")[0]] += 1
    return {folder: next((owner for owner, _ in found.most_common(1)), "") for folder, found in owners.items()}


def split(text: str) -> list[str]:
    """Return the parts of an answer with commas."""
    return [part.strip() for part in text.split(",") if part.strip()]


# ---------------------------------------------------------------- setup


def ask_all(words: Texts, zone: str) -> tuple[Path, dict[str, object]]:
    """Ask every question, and return the vault and the values of the config."""
    setup = Setup(words)
    vault = setup.ask_vault()
    setup.ask_languages()
    setup.values["timezone"] = zone
    setup.ask_git()
    setup.ask_groups()
    setup.ask_details(setup.ask_sources())
    setup.ask_boxes()
    setup.ask_triggers()
    setup.read_notes(vault)
    return vault, setup.values


def system_zone() -> str:
    """Return the name of the time zone of the computer."""
    parts = Path("/etc/localtime").resolve().parts
    names = [index for index, part in enumerate(parts) if part.startswith("zoneinfo")]
    return "/".join(parts[names[-1] + 1 :]) if names else "UTC"


def confirm(words: Texts, key: str, **values: object) -> bool:
    """Ask for a yes."""
    answer = terminal.text(f"{words.say(key, **values)} ({words.say('yes')}/{words.say('no')})", words.say("yes"))
    return answer.lower() in (words.say("yes"), words.say("yes")[0])


def write_config(path: Path, text: str, words: Texts) -> bool:
    """Show the config and write it after a yes."""
    print(f"\n{path}\n\n{text}")
    if path.exists():
        print(words.say("init_exists", path=path))
    if not confirm(words, "init_write"):
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    return write_changed(path, text) or True


def templates(vault: Path) -> dict[Path, str]:
    """Return the templates with no board, and the line for each one."""
    places = obsidian.note_places(vault)
    paths = {kind: vault / f"{place['template'].removesuffix('.md')}.md" for kind, place in places.items()}
    return {
        path: obsidian.embed(kind)
        for kind, path in paths.items()
        if path.is_file() and f"boards/{kind}/" not in path.read_text(encoding="utf-8")
    }


def offer_embeds(vault: Path, words: Texts) -> None:
    """Offer to add the board to each template that does not have it."""
    for path, line in templates(vault).items():
        if confirm(words, "init_template", path=path.relative_to(vault), line=line):
            write_changed(path, with_embed(path.read_text(encoding="utf-8"), line))


def with_embed(text: str, line: str) -> str:
    """Return a template with the board after its properties."""
    head, mark, rest = text.partition("\n---\n") if text.startswith("---\n") else ("", "", text)
    return f"{head}{mark}{line}\n\n{rest.lstrip()}"


def last_words(values: dict[str, object], words: Texts) -> None:
    """Tell what the user does by hand."""
    print(words.say("init_embed", line="![[Spigolature/boards/home]]"))
    for name in ("jira", "linear"):
        if values.get(f"{name}.enabled"):
            print(words.say("init_save_token", name=name))


def run(path: Path, words: Texts) -> bool:
    """Ask the questions, write the config, the style and the templates, and tell if the user said yes."""
    if not terminal.is_terminal():
        raise UserError("init_no_terminal", path=path)
    vault, values = ask_all(words, system_zone())
    if not write_config(path, toml.document(values), words):
        return False
    if confirm(words, "init_style", path=obsidian.style_path(vault)):
        obsidian.install_style(vault)
    offer_embeds(vault, words)
    last_words(values, words)
    return True


# ---------------------------------------------------------------- sources on and off


def is_on(settings: config.Config, name: str) -> bool:
    """Tell if a source is on in the config."""
    states = {
        "git": True,
        "github": settings.github,
        "gitlab": settings.gitlab,
        "jira": settings.jira is not None,
        "linear": settings.linear is not None,
        "documents": bool(settings.documents.folders),
    }
    return states.get(name, name in settings.agents)


def agents_with(settings: config.Config, name: str, on: bool) -> list[str]:
    """Return the agents of the config with one of them on or off."""
    return [agent for agent in AGENTS if (on if agent == name else agent in settings.agents)]


def with_source(text: str, settings: config.Config, name: str, on: bool) -> str:
    """Return the config file with a source on or off."""
    if name in SERVICES:
        return toml.with_value(text, f"{name}.enabled", on)
    if name in AGENTS:
        return toml.with_value(text, "ai.sources", agents_with(settings, name, on))
    raise UserError("source_by_hand", source=name)


def set_sources(path: Path, wanted: dict[str, bool]) -> None:
    """Turn some sources on or off. The new file must be valid before it takes the place of the old one."""
    text = path.read_text(encoding="utf-8")
    draft = path.with_name(f".{path.name}.check")
    try:
        for name, on in wanted.items():
            draft.write_text(text, encoding="utf-8")
            text = with_source(text, config.load(draft), name, on)
        draft.write_text(text, encoding="utf-8")
        config.load(draft)
    finally:
        draft.unlink(missing_ok=True)
    write_changed(path, text)


def changeable(settings: config.Config, words: Texts) -> list[Option]:
    """Return the sources that need no other setting, on or off as in the config."""
    names = (*SERVICES, *AGENTS)
    return [replace(item, on=is_on(settings, item.name)) for item in source_options(words) if item.name in names]


def choose_sources(path: Path, settings: config.Config, words: Texts) -> None:
    """Show the list of the sources, and change the ones that the user changed."""
    options = changeable(settings, words)
    before = {option.name for option in options if option.on}
    changed = before ^ {*terminal.choose_many(options)}
    set_sources(path, {name: name not in before for name in sorted(changed)})

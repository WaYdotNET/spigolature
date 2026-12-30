"""The command line."""

import argparse
import datetime as dt
import subprocess
import sys
from collections.abc import Callable, Sequence
from importlib.metadata import version
from pathlib import Path

from spigolature import config, demo, doctor, forget, scan, setup, state, terminal, texts
from spigolature.config import Config
from spigolature.errors import UserError
from spigolature.scan import Report
from spigolature.triggers import apply as triggers

type Words = texts.Texts

LOG_LINES = 5


def words_for(path: Path) -> Words:
    """Return the words in the languages of a config file, then in English."""
    return texts.load(dict.fromkeys([*config.languages_of(path), texts.DEFAULT]))


# ---------------------------------------------------------------- output


def message(words: Words, key: str, values: dict) -> str:
    """Return a message. A source has its full name."""
    names = {"source": words.say(f"source_{values['source']}")} if "source" in values else {}
    return words.say(key, **{**values, **names})


def tell(report: Report, words: Words) -> str:
    """Print what a scan did, and return its last line."""
    for key, values in report.warnings:
        print(words.say("warning", text=message(words, key, values)), file=sys.stderr)
    done = words.say("run_done", days=report.days, files=report.files)
    print(done)
    return done


# ---------------------------------------------------------------- commands


def now_of(settings: Config) -> dt.datetime:
    """Return the current time in the time zone of the user."""
    return dt.datetime.now(settings.timezone)


def detach(args: argparse.Namespace) -> None:
    """Start the same run in a new process that lives after its caller."""
    command = [sys.executable, "-m", "spigolature", "run", "--live", "--by", args.by, "--config", str(args.config)]
    streams = dict.fromkeys(("stdin", "stdout", "stderr"), subprocess.DEVNULL)
    subprocess.Popen(command, start_new_session=True, **streams)


def is_new(args: argparse.Namespace, settings: Config) -> bool:
    """Tell if a live run has nothing to do, because the last one is new."""
    return args.live and not args.force and state.age() < settings.refresh.min_age


def run_scan(args: argparse.Namespace, words: Words) -> None:
    """Run one scan, or do nothing when the data is new or when another run works now."""
    settings = config.load(args.config)
    if args.detach:
        return None if is_new(args, settings) else detach(args)
    with state.only_one(wait=not args.live or args.force) as mine:
        # The age is read with the lock: a run that ended just now makes this one useless.
        if not mine or is_new(args, settings):
            return print(words.say("run_new"))
        now = now_of(settings)
        done = tell(scan.run(settings, now, fast=args.live), words)
        state.log(args.by, done, now)


def run_backfill(args: argparse.Namespace, words: Words) -> None:
    """Scan the past."""
    settings = config.load(args.config)
    with state.only_one(wait=True):
        tell(
            scan.backfill(
                settings, args.since, now_of(settings), lambda first, last: print(f"{first} … {last}", flush=True)
            ),
            words,
        )


def run_render(args: argparse.Namespace, words: Words) -> None:
    """Write every board again."""
    settings = config.load(args.config)
    with state.only_one(wait=True):
        tell(scan.render_all(settings, now_of(settings)), words)


def trigger_line(name: str, on: bool, changed: bool, words: Words) -> str:
    """Return the state of a trigger."""
    states = [words.say("state_on" if on else "state_off"), *([words.say("state_changed")] if changed else [])]
    return f"{words.say(f'trigger_{name}'):<24}{', '.join(states)}"


def run_apply(args: argparse.Namespace, words: Words) -> None:
    """Make the timers and the hooks the same as the config."""
    for name, (on, changed) in triggers.apply(config.load(args.config), args.config).items():
        print(trigger_line(name, on, changed, words))


def run_status(args: argparse.Namespace, words: Words) -> None:
    """Show what starts a scan, and the last ones."""
    for name, on in triggers.status().items():
        print(trigger_line(name, on, False, words))
    age, log = state.age(), state.log_path()
    print(
        words.say("status_never") if age == float("inf") else words.say("status_age", time=words.duration(age / 3600))
    )
    print("\n".join(log.read_text(encoding="utf-8").splitlines()[-LOG_LINES:]) if log.exists() else "")


def run_init(args: argparse.Namespace, words: Words) -> None:
    """Ask the questions of the setup, then make the first scan."""
    if not setup.run(args.config, words):
        return print(words.say("init_stopped"))
    run_apply(args, words)
    args.live = args.force = args.detach = False
    run_scan(args, words)


def change_sources(args: argparse.Namespace, settings: Config, words: Words) -> None:
    """Change one source, or show the list when the command has no name."""
    if args.change:
        setup.set_sources(args.config, {args.name: args.change == "on"})
    elif terminal.is_terminal():
        setup.choose_sources(args.config, settings, words)


def run_sources(args: argparse.Namespace, words: Words) -> None:
    """Show the sources, change them, or delete the data of one."""
    if args.change == "forget":
        return forget_source(args.name, config.load(args.config), words)
    change_sources(args, config.load(args.config), words)
    settings = config.load(args.config)
    for name in setup.SOURCES:
        print(f"[{'x' if setup.is_on(settings, name) else ' '}] {words.say(f'source_{name}')}")


def forget_source(name: str, settings: Config, words: Words) -> None:
    """Delete the data of a source that is off, after a yes."""
    if setup.is_on(settings, name):
        raise UserError("forget_is_on", source=name)
    if setup.confirm(words, "forget_sure", source=words.say(f"source_{name}")):
        with state.only_one(wait=True):
            tell(forget.forget(settings, name, now_of(settings)), words)


def run_doctor(args: argparse.Namespace, words: Words) -> None:
    """Check everything. A problem gives a wrong exit code."""
    good = True
    for is_good, text in doctor.run(config.load(args.config), args.config, words):
        print(f"{'✓' if is_good else '✗'} {text}")
        good = good and is_good
    if not good:
        raise UserError("doctor_problems")


def run_demo(args: argparse.Namespace, words: Words) -> None:
    """Write a vault with false data."""
    if args.folder.exists() and any(args.folder.iterdir()):
        raise UserError("demo_not_empty", path=args.folder)
    languages = [args.language, *(name for name in texts.available() if name != args.language)]
    demo.make(args.folder, languages, dt.datetime.now().astimezone())
    print(words.say("demo_done", path=args.folder))


# ---------------------------------------------------------------- arguments


def arguments(argv: Sequence[str] | None) -> argparse.Namespace:
    """Read the command line."""
    words = words_for(config.DEFAULT_PATH)
    parser = argparse.ArgumentParser(prog="spigolature", description=words.say("help_command"))
    parser.add_argument(
        "--version", action="version", version=f"%(prog)s {version('spigolature')}", help=words.say("help_version")
    )
    commands = parser.add_subparsers(dest="command", required=True, metavar=words.say("help_metavar"))

    def add(name: str, action: Callable) -> argparse.ArgumentParser:
        found = commands.add_parser(name, help=words.say(f"help_{name}"), description=words.say(f"help_{name}"))
        found.set_defaults(action=action)
        found.add_argument(
            "--config", type=Path, default=config.DEFAULT_PATH, help=words.say("help_config", path=config.DEFAULT_PATH)
        )
        return found

    run_parser = add("run", run_scan)
    for flag in ("live", "force", "detach"):
        run_parser.add_argument(f"--{flag}", action="store_true", help=words.say(f"help_{flag}"))
    run_parser.add_argument("--by", default="hand", help=words.say("help_by"))
    add("backfill", run_backfill).add_argument(
        "--from",
        dest="since",
        type=dt.date.fromisoformat,
        required=True,
        metavar="YYYY-MM-DD",
        help=words.say("help_from"),
    )
    add("render", run_render)
    add("apply", run_apply)
    add("status", run_status)
    add("init", run_init).set_defaults(by="init")
    sources = add("sources", run_sources)
    sources.add_argument("change", nargs="?", choices=("on", "off", "forget"), help=words.say("help_change"))
    sources.add_argument("name", nargs="?", choices=setup.SOURCES, help=words.say("help_name"))
    add("doctor", run_doctor)
    demo_parser = add("demo", run_demo)
    demo_parser.add_argument("folder", type=Path, help=words.say("help_folder"))
    demo_parser.add_argument(
        "--language", choices=texts.available(), default=texts.DEFAULT, help=words.say("help_language")
    )
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    """Run a command and return its exit code."""
    args = arguments(argv)
    words = words_for(args.config)
    try:
        args.action(args, words)
    except terminal.Stopped:
        print(f"\n{words.say('init_stopped')}")
    except UserError as error:
        print(words.say("error", text=message(words, error.key, error.values)), file=sys.stderr)
        return 1
    return 0


def run() -> None:
    """Start the command."""
    sys.exit(main())

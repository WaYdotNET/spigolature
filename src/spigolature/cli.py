"""The command line."""

import argparse
import datetime as dt
import subprocess
import sys
from collections.abc import Callable, Sequence
from pathlib import Path

from spigolature import config, scan, state, texts
from spigolature.config import Config
from spigolature.errors import UserError
from spigolature.scan import Report

type Words = texts.Texts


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
        tell(scan.backfill(settings, args.since, now_of(settings), lambda month: print(words.period(month))), words)


def run_render(args: argparse.Namespace, words: Words) -> None:
    """Write every board again."""
    settings = config.load(args.config)
    with state.only_one(wait=True):
        tell(scan.render_all(settings, now_of(settings)), words)


# ---------------------------------------------------------------- arguments


def arguments(argv: Sequence[str] | None) -> argparse.Namespace:
    """Read the command line."""
    words = words_for(config.DEFAULT_PATH)
    parser = argparse.ArgumentParser(prog="spigolature", description=words.say("help_command"))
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
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    """Run a command and return its exit code."""
    args = arguments(argv)
    words = words_for(args.config)
    try:
        args.action(args, words)
    except UserError as error:
        print(words.say("error", text=words.say(error.key, **error.values)), file=sys.stderr)
        return 1
    return 0


def run() -> None:
    """Start the command."""
    sys.exit(main())

"""The command line."""

import argparse
import datetime as dt
import sys
from collections.abc import Sequence
from pathlib import Path

from spigolature import config, scan, texts
from spigolature.errors import UserError


def words_for(path: Path) -> texts.Texts:
    """Return the words in the languages of a config file, then in English."""
    return texts.load(dict.fromkeys([*config.languages_of(path), texts.DEFAULT]))


def arguments(argv: Sequence[str] | None) -> argparse.Namespace:
    """Read the command line."""
    words = words_for(config.DEFAULT_PATH)
    parser = argparse.ArgumentParser(prog="spigolature", description=words.say("help_command"))
    commands = parser.add_subparsers(dest="command", required=True)
    run_parser = commands.add_parser("run", help=words.say("help_run"), description=words.say("help_run"))
    run_parser.add_argument(
        "--config", type=Path, default=config.DEFAULT_PATH, help=words.say("help_config", path=config.DEFAULT_PATH)
    )
    return parser.parse_args(argv)


def warnings(report: scan.Report, words: texts.Texts) -> list[str]:
    """Return a message for each thing that the scan did not read."""
    repos = [words.say("git_repo_failed", path=path) for path in report.broken_repos]
    sources = [
        words.say("source_failed", source=words.say(f"source_{name}"), reason=reason)
        for name, reason in report.failures.items()
    ]
    return repos + sources


def run_scan(path: Path, words: texts.Texts) -> None:
    """Run one scan and tell what it did."""
    settings = config.load(path)
    report = scan.run(settings, dt.datetime.now(settings.timezone).date())
    for warning in warnings(report, words):
        print(words.say("warning", text=warning), file=sys.stderr)
    print(words.say("run_done", days=report.days, repos=words.count("repos", report.repos), files=report.files))


def main(argv: Sequence[str] | None = None) -> int:
    """Run a command and return its exit code."""
    args = arguments(argv)
    words = words_for(args.config)
    try:
        run_scan(args.config, words)
    except UserError as error:
        print(words.say("error", text=words.say(error.key, **error.values)), file=sys.stderr)
        return 1
    return 0


def run() -> None:
    """Start the command."""
    sys.exit(main())

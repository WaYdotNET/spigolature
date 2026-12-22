# spigolature — instructions for coding agents

`spigolature` is a Python package. It scans git, the code hosts, the card tools and the sessions of the coding agents, and writes work dashboards in an Obsidian vault. *Spigolature*: gleanings, what stays in the field after the harvest.

Before you start, read `AGENTS.local.md` if it exists. It has the private paths and the decisions, and git ignores it.

## Zero Waste

Each choice follows these rules. If a change breaks one of them, say it before you write the code.

1. **Reuse what exists.** No manual entry, and no AI call to collect data.
2. **Lose nothing.** A commit, a card or a session that a scan saw stays in its day.
3. **Write only what changed.** A run with no news writes no file.
4. **Ask only what is new.** A source that is off gets no request.
5. **Show only what helps.** Each box asks for an action or shows a trend. An empty box does not appear.
6. **Ship little.** No JavaScript, no fonts, no images, and no dependency for a job that the standard library does.

## Privacy

This repository will be public. Files, commits, tests and pull requests never contain company names, real cards, real pull requests, emails or paths of a real vault. Test data is false. Private pointers go in `AGENTS.local.md`.

## Code

- Python 3.15 or later, the same as `ai-tabs`. Use its new features when they make the code simpler. `uv`, `ruff`, `pytest`.
- Code, comments, commits and documents are in English.
- The texts that the user sees are in English and Italian, in language files, never in the code.
- No test uses the network.
- Before a commit: `uv run ruff format`, `uv run ruff check`, `uv run scripts/check_complexity.py src scripts tests`, `uv run pytest -q`, `python3 scripts/check_private_terms.py`.
- The package writes only in its own folder of the vault. It never writes in the text of the user.

## Agent skills

### Issue tracker

Tickets are Markdown files in the private Obsidian vault of the maintainer, not GitHub issues. See `docs/agents/issue-tracker.md`.

### Triage labels

The five default roles, as the `triage` property of a ticket. See `docs/agents/triage-labels.md`.

### Domain docs

Single-context: one `GLOSSARY.md` and `docs/adr/` at the root. See `docs/agents/domain.md`.

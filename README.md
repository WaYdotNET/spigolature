<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/WaYdotNET/spigolature/main/docs/brand/logo-dark.png">
    <img src="https://raw.githubusercontent.com/WaYdotNET/spigolature/main/docs/brand/logo.png" alt="spigolature" width="480">
  </picture>
</p>

<p align="center"><b>Your work dashboards in Obsidian, from the traces that the work already leaves.</b></p>

*Spigolature*: gleanings, what stays in the field after the harvest.

Your day is already written: in the commits, in the pull requests, in the cards, in the sessions with the coding agents. `spigolature` collects it and writes it in your vault as plain notes. You type nothing, and no AI reads your data unless you ask for a review.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/WaYdotNET/spigolature/main/docs/screenshots/home-dark.png">
  <img src="https://raw.githubusercontent.com/WaYdotNET/spigolature/main/docs/screenshots/home.png" alt="The home: where the work waits, on your turn and on the turn of others, trends, AI usage and a map of the year">
</picture>

*The data in the pictures is false. `spigolature demo` makes the same vault for you.*

## What you get

- **A home** that shows where the work waits: what is your turn, what is the turn of others, and from when. It has the sessions of the agents, the reviews to do, and the pull requests to merge or to repair.
- **A board for each day**, ready for the stand-up, and one for each week, month, quarter and year.
- **Trends with a meaning.** Each number has its usual value next to it, and a color only when the change is good or bad. The time to merge has two parts: the wait for the first review, and what comes after it.
- **A report on one screen**: the last three years side by side, how the numbers move, what works and what to watch. There is one for your work, one for your personal projects and one for everything.
- **The use of the coding agents**: a ranking of the tools, the models and the projects by tokens, and the cost by project, account and model, at list price.
- **Your notes stay yours.** The boards are in their own folder, and you show one with a line: `![[Spigolature/boards/home]]`.

<img src="https://raw.githubusercontent.com/WaYdotNET/spigolature/main/docs/screenshots/month.png" alt="The board of a month">

<img src="https://raw.githubusercontent.com/WaYdotNET/spigolature/main/docs/screenshots/report.png" alt="The report: three years side by side, how the numbers move, what works and what to watch">

## Try it in one minute

You need [uv](https://docs.astral.sh/uv/), which also gets the right Python (3.15 or later).

```sh
uvx spigolature demo ~/spigolature-demo
```

Open the folder as a vault in Obsidian, then open the note `Home`. The data is false, and nothing reads your files.

## Install

```sh
uv tool install spigolature
spigolature init
```

`init` finds your vaults, asks which sources and which boxes you want, and shows each change before it writes it. Then it makes the first scan. macOS and Linux work. Windows does not.

To read the past too:

```sh
spigolature backfill --from 2026-01-01
```

It reads one month at a time. If it stops, start it again: a complete day gets no request.

To upgrade:

```sh
uv tool upgrade spigolature
spigolature render
```

`render` updates the style in the vault and writes every page again. If you changed `.obsidian/snippets/spigolature.css`, your file stays as it is.

## Sources

The list of `init` also opens later, with `spigolature sources`. A source that is off gets no request.

| Source | What it reads | What it needs |
|---|---|---|
| git | your commits, in every branch | the folders of your repositories |
| GitHub | pull requests that you opened, merged and reviewed, and the open ones | [`gh`](https://cli.github.com), logged in |
| GitLab ¹ | the same for merge requests, with your approvals as reviews | [`glab`](https://gitlab.com/gitlab-org/cli), logged in |
| Jira | the cards that you moved or created, and the ones that your commits name | your site, your email, a token |
| Linear ¹ | the same for issues | a token |
| Claude Code, omp | the title, the model, the tokens and the account of each session | nothing, the files are on your computer |
| Vault documents | notes with a `type` and a `status`, such as plans and specs | their folders |

¹ The tests use answers from the documentation. If you use it with a real account, [tell us how it goes](https://github.com/WaYdotNET/spigolature/issues).

### Tokens

A token is never in the config file. Save it in the keychain, with the name `spigolature-jira` or `spigolature-linear`:

```sh
# macOS: it asks for the token
security add-generic-password -a "$USER" -s spigolature-jira -w

# Linux, with libsecret
secret-tool store --label "spigolature jira" service spigolature-jira
```

On a computer with no keychain, use the variables `SPIGOLATURE_JIRA_TOKEN` and `SPIGOLATURE_LINEAR_TOKEN`.

## What starts a scan

No program waits in the background. You select what starts a scan, in one place:

```toml
[refresh]
daily = "08:30"            # "off" for no daily job
interval = "off"           # for example "30m"
hooks = ["claude", "omp"]  # a scan after each answer of an agent
min_age = "10m"            # with newer data, a scan does nothing
```

Then run `spigolature apply`. It makes the jobs of the system and the hooks the same as the file, and it does not touch your other hooks. An agent never waits: the scan works in its own process, and when more sessions end together, only one scan works.

`spigolature status` shows what is on and the last scans. `spigolature doctor` checks everything.

## Config

`init` writes `~/.config/spigolature/config.toml`. This is a full example:

```toml
vault = "~/notes"
languages = ["en", "it"]   # the first one is on the boards
timezone = "Europe/Rome"   # a day starts at midnight here
properties = true          # write numbers in the properties of your notes

[git]
roots = ["~/work", "~/personal"]
authors = ["me@example.com"]
exclude = ["*/test/*"]

[github]
enabled = true
bots_count_as_review = false
approval_checks = []       # checks that stay red until a person approves, such as ["needs-approval"]

[jira]
enabled = true
site = "https://example.atlassian.net"
email = "me@example.com"
team_project = "SHOP"      # for the team box

[ai]
sources = ["claude", "omp"]
accounts = { "a1b2c3d4" = "Work" }

[groups]                   # the first group that matches wins, "*" is everything else
Work = ["my-company", "cards"]
Personal = ["*"]

[report]
opens = "Work"             # the report that the home links, "" is the one of everything

[documents]
folders = ["plans"]

[home]
boxes = ["sessions", "reviews", "changes", "cards", "trends", "last_day", "documents", "team", "ai", "year"]

[notes.daily]
folder = "Diary"
format = "YYYY-MM-DD"      # the same as in Obsidian

[refresh]
daily = "08:30"
```

- **`[notes.*]`** tells where your periodic notes are: `daily`, `weekly`, `monthly`, `quarterly`, `yearly`. The links of the boards then go to your notes.
- **`[groups]`** makes a report for each group. `init` finds the folders of your repositories and asks which ones are for work and which ones are personal. Each text is a folder below your `roots`, the owner of a repository on GitHub or GitLab, or both with the repository, such as `my-company/shop`. A card has no repository: `cards` gives all of them to a group, and `cards/SHOP` only the ones of a project. The AI sessions are only in the report of everything.
- **`sessions`**, **`reviews`** and **`changes`** are one box, in the place of the first one. A bar tells how long a pull request waits: from the review request, the approval, the changes requested or the first red check. A session has its hour, and no bar. When the source does not tell when a wait started, there is no bar. A bar is full at 30 days.
- **`approval_checks`** has the checks that are red only because an approval is missing. A pull request with no other red check is not something to repair: it waits for a review. If nobody was asked for one, it is in "Ask for a review".
- **`cards`** has the cards in progress. A card has no trace when no commit, no pull request and no AI session of the last 14 days has its key. An open pull request is also a trace, but only with the box `changes` on.
- **`sessions`** shows the sessions of the agents that stopped, asked you something or finished a turn in the last day. A finished turn can be finished work: the files of the sessions do not tell the difference. The home changes when a scan runs, so it is not a live view.
- **`ai`** ranks the tools, the models and the projects by tokens. Most tokens are the ones that the cache gives again, and the title says how many. The work in a folder that is not a repository has its own line.
- **`properties = true`** writes `merged`, `reviews`, `cards`, `ai_cost` and other properties in those notes, only after the period ends. A Bases table can sort and filter them.
- **`team`** shows how many cards each person has in progress. It has the names of your colleagues, so it is off by default. It is the work of now, and not a score.
- **`[review]`**, with `enabled = true`, sends the digest of a quarter or of a year to a model, with a command such as `["claude", "-p"]`. It is off by default. The digest has the counts of everything, by repository, project and status, and at most 150 titles of each list: merged pull requests, cards and open documents. The repositories and the projects share these places, so a large one does not hide the others.

## Your data

- Everything is in your vault, in the folder `Spigolature`: one JSON file for each day in `data`, and the pages in `boards`. You can delete `boards` at any time: `spigolature render` writes it again with no network.
- [The day file](https://github.com/WaYdotNET/spigolature/blob/main/docs/data.md) describes the JSON, if you want to read it with another tool.
- A commit, a card or a session that a scan saw stays, also when the branch goes away or the agent deletes its old sessions.
- When a service does not answer, the page says it and shows the last good data. An error never looks like a zero.
- The network calls go only to the sources that are on and, if you turn it on, to the command of `[review]`. There is no telemetry.
- The sessions give only titles and numbers, and never the text of a conversation.
- **The pages have the titles of your pull requests and cards. Think about it before you publish or share the vault.**
- `spigolature sources off jira`, then `spigolature sources forget jira`, deletes the data of a source.

The costs are the list prices of the APIs, with their date. They are not your bill: a subscription costs less.

## Zero Waste

Each choice follows the same rules:

1. Reuse what exists. No manual entry, and no AI to collect data.
2. Lose nothing.
3. Write only what changed. A scan with no news leaves your files as they are.
4. Ask only what is new.
5. Show only what helps. An empty box does not appear.
6. Ship little: no dependency, no JavaScript, no fonts, no images. The style has less than 12 KB.

## Commands

| Command | What it does |
|---|---|
| `init` | guided setup |
| `run` | read the last 7 days and write the pages that change |
| `run --live` | the same with the fast sources only, and nothing when the data is new |
| `backfill --from DATE` | read the past |
| `render` | write every page again from the saved data, and update the style |
| `sources` | the list of the sources, on and off |
| `apply`, `status` | the timers and the hooks |
| `doctor` | check that everything works |
| `demo FOLDER` | a vault with false data |

## Remove it

Do these steps in this order. The timers and the hooks call the program, so they go first.

1. In `~/.config/spigolature/config.toml`, set `daily = "off"`, `interval = "off"` and `hooks = []` below `[refresh]`. Then run `spigolature apply`.
2. In Obsidian, open **Settings → Appearance → CSS snippets** and turn off `spigolature`. Then delete `.obsidian/snippets/spigolature.css` in your vault.
3. Delete the config and the cache:

   ```sh
   rm -r ~/.config/spigolature
   rm -r ~/Library/Caches/spigolature   # macOS
   rm -r ~/.cache/spigolature           # Linux
   ```

4. If you saved a token, delete it. For Linear, the name is `spigolature-linear`:

   ```sh
   security delete-generic-password -s spigolature-jira   # macOS
   secret-tool clear service spigolature-jira             # Linux
   ```

5. Remove the program: `uv tool uninstall spigolature`.

Your data stays in the vault until you delete the folder `Spigolature`. The agents delete their old sessions, so this can be the only copy. The links and the properties in your notes also stay.

## Development

```sh
uv sync
uv run pytest
uv run ruff check
uv run scripts/check_complexity.py src scripts tests
```

A source is one file in `src/spigolature/sources`, and a language is one file in `src/spigolature/text`. No test uses the network. The rules of the project are in [AGENTS.md](https://github.com/WaYdotNET/spigolature/blob/main/AGENTS.md).

## Contributors

The people and the tools that work on this project are in [CONTRIBUTORS.md](https://github.com/WaYdotNET/spigolature/blob/main/CONTRIBUTORS.md).

## License

[MIT](https://github.com/WaYdotNET/spigolature/blob/main/LICENSE)

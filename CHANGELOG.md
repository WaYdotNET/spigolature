# Changelog

All notable changes to this project are in this file. The versions follow [Semantic Versioning](https://semver.org).

## [Unreleased]

## [0.7.0] - 2026-12-30

- "PRs with no news" on the home opens a search of GitHub, with the oldest first. Before, there was only a number.
- The review of a quarter or of a year sees all the work. Before, each list stopped after 150 lines in the order of the name, so complete repositories and projects were missing, and the model did not know it. Now it gets the counts of everything, and the repositories and the projects share the 150 titles.
- The model also knows how many documents are closed. Before, it got only the open ones and could say that none was closed.
- The final reviews of the periods that ended stay as they are. The ones of the current quarter and year change on the next Monday, or when the period ends.

## [0.6.0] - 2026-12-30

- The home has a new column, "Ask for a review": your open PRs that wait for a review that nobody was asked to do. Before, they were in the turn of others.
- A PR to repair says which check is red, for example "unit-test +1". The hint has all the names.
- "Cards in progress" counts the cards with no trace of work. No commit, no PR and no AI session of the last 14 days names them, and no open PR does. They are the first ones of the box. Before, it trusted the date of the last change, which a bulk change moves.
- The number of the merged PRs has a note with the opened ones of the same days, for example "91 opened". The open work grows when they are more.
- `approval_checks` in `[github]` has the names of the checks that stay red until a person approves. A PR that has only these red checks waits for a review, and it is not something to repair.
- A PR with a conflict stays in "PRs to repair" when the main branch changes. Before, GitHub did not know the conflict for some minutes, and the PR could look ready to merge.
- A bar of the waits is full at 30 days. Before, one very old PR made all the other bars too short to see.
- `spigolature --version` prints the version.
- The README tells how to remove the program, and `docs/data.md` describes the day files.
- The pages are lighter. The squares of the year map have a hint and no link, so the home is much smaller. To open a past day, use the calendar of Obsidian.
- The board of a month has no lists of PRs and documents. They are in its weeks, which the board links.
- The style in the vault has no comments. The package keeps them.

## [0.5.0] - 2026-12-30

- The time to merge has two parts on the home: the wait for the first review of another person, and the time from that review to the merge. They count only the merged PRs of GitHub with a review, and they say how many these are. With no review at all, the home keeps the time from open to merge. The report and the boards of the periods do not change.
- After the upgrade, a scan reads the last 7 days of GitHub again, one time. To have the numbers of the weeks before, run `spigolature backfill --from` with a date of about two months ago.
- The day files are version 2. Version 0.4.0 cannot read them, and it says so. The new version reads the old files.
- A period with nothing to measure has a dash in the small columns, and not a zero.

## [0.4.0] - 2026-12-30

- The home shows where the work waits: what is your turn, what is the turn of others, and from when. One box takes the place of the bar of the open PRs and of the lists of sessions, reviews, PRs to merge and PRs to repair. The config does not change.
- The time of a wait starts from what happened: the review request, the approval, the changes requested or the first red check. A PR that is old but approved today waits from today. GitHub does not tell when a conflict started, so a conflict has no time. The PRs of GitLab have no time yet.
- A scan of GitHub reads more data for each open PR, so it can take about two times longer.
- The cards in progress are side by side when their box is wide.

## [0.3.0] - 2026-12-26

- The home shows the sessions of Claude Code and omp that wait for you: an open question, a stop, a message with no answer, and a turn that finished in the last day. If you have `[home]` in your config, add `"sessions"` to `boxes`.
- The box `ai` of the home is now a ranking by tokens of the last 30 days: the tools, the models and the projects, with the change from the 30 days before, and who does the work. The costs by account stay in the boards of the periods.
- Two projects with the same short name are two projects in the AI usage. Before, their costs were one sum.
- A folder that is not a repository, such as the one that has all your repositories, is not a project. The ranking shows its tokens in a line below the projects.

## [0.2.2] - 2026-12-26

- After an upgrade, the next scan or `spigolature render` updates the style in the vault. Before, only `init` did it, so an upgrade did not bring the fixes of the style. A style that you changed stays as it is.

## [0.2.1] - 2026-12-26

Thanks to [Marco Zuccaroli](https://github.com/mzuccaroli) for all the fixes of this version ([#11](https://github.com/WaYdotNET/spigolature/pull/11)).

- The closed lists under a board have their color again in Obsidian 1.16, and keep it in the older versions.
- The closed lists stay in their box in Live Preview. Their HTML was on more lines, and Obsidian showed it as text.
- A board does not show its properties, also when Obsidian shows the ones of the other notes.
- The links to other notes have the colors of the board, and not the ones of Obsidian.
- In a narrow page, the names next to the bars are not cut, six numbers are two lines of three, and a box with bars is as tall as its content.

## [0.2.0] - 2026-12-23

- The report starts with one screen: the last three years, how the numbers move, what works and what to watch. The numbers decide the notes, with no AI.
- `[groups]` in the config makes a report for each group, for example work and personal projects. `init` asks for them, and `opens` in `[report]` selects the one that the home links.
- The report has a column for each year and for each quarter. The change of the open year compares the same days of the year before.
- The tables of the report are closed, and a click opens them. They count the merged PRs, as the other pages do.
- The review of a year gets the same numbers.
- The AI cost for one merged PR counts only the PRs merged from the day when the cost has regular data. The old number was too low.
- A change that is good or bad has its color again. All of them were gray.
- A tile with only one value has no columns, and its number does not push them out of the box.
- On a phone, the tables of the report scroll inside the page. On paper, a board has no closed lists.

## [0.1.0] - 2026-12-23

The first version.

- Boards for each day, week, month, quarter and year, a home and a report, as plain notes of an Obsidian vault.
- Eight sources: git, GitHub, GitLab, Jira, Linear, Claude Code, omp and the documents of the vault.
- `spigolature init`, a guided setup that shows every change before it writes it.
- `spigolature apply`, for the daily job, the interval and the hooks of Claude Code and omp, on macOS and Linux.
- `spigolature backfill`, for the past, and `spigolature render`, to write every page again with no network.
- English and Italian.

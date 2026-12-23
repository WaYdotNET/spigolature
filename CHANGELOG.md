# Changelog

All notable changes to this project are in this file. The versions follow [Semantic Versioning](https://semver.org).

## [Unreleased]

- The report compares the last four years, each one up to the same day, with a column for each quarter.
- `[groups]` in the config splits that comparison, for example in work and personal projects.
- The review of a year gets the same numbers.
- The AI cost for one merged PR counts only the PRs merged after the first day with a cost. The old number was too low.
- A change that is good or bad has its color again. All of them were gray.
- On a phone, the tables of the report scroll inside the page.

## [0.1.0] - 2026-12-23

The first version.

- Boards for each day, week, month, quarter and year, a home and a report, as plain notes of an Obsidian vault.
- Eight sources: git, GitHub, GitLab, Jira, Linear, Claude Code, omp and the documents of the vault.
- `spigolature init`, a guided setup that shows every change before it writes it.
- `spigolature apply`, for the daily job, the interval and the hooks of Claude Code and omp, on macOS and Linux.
- `spigolature backfill`, for the past, and `spigolature render`, to write every page again with no network.
- English and Italian.

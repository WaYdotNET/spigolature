# Issue tracker: Obsidian vault

Specs and tickets for this repo are Markdown files in a private Obsidian vault. `AGENTS.local.md` gives the folder, called `TRACKER` here. If that file does not exist, ask the user where the tickets are. Do not create GitHub issues.

## Conventions

- A spec is `TRACKER/specs/YYYY-MM-DD-<topic>-design.md`.
- A ticket is one file: `TRACKER/tickets/<feature>/YYYY-MM-DD-<NN>-<slug>.md`. `NN` starts from `01` in each feature. Never put more than one ticket in a file.
- Comments go at the end of the file, under `## Comments`, with the date.

A ticket starts with this frontmatter:

```yaml
---
type: ticket
repos: [private/spigolature]
date: YYYY-MM-DD
status: draft          # draft, approved, in-progress, on-hold, implemented, abandoned
triage: needs-triage   # see triage-labels.md
feature: <feature>
blocked_by: []         # numbers of the same feature, for example [01, 02]
prs: []
tags: []
---
```

`status` says where the work is. `triage` says who must act next.

## When a skill says "publish to the issue tracker"

Create a ticket file, and the folder of the feature if it does not exist. For a spec, create the spec file.

## When a skill says "fetch the relevant ticket"

Read the file. The user gives the path, or the feature and the number.

## States

- **Ready to start:** `status: approved`, and every ticket in `blocked_by` is `implemented`.
- **Start:** set `status: in-progress` and save, before any other work.
- **Close:** set `status: implemented`, or `abandoned` with the reason under `## Comments`.
- **Pull request:** add `<owner>/<repo>#<number>` to `prs`. The text of the pull request is public, so it does not link the ticket.

## Wayfinding operations

Used by `/wayfinder`. The **map** is a file with one **child** file per ticket.

- **Map**: `TRACKER/tickets/<effort>/YYYY-MM-DD-00-map.md` (the Notes / Decisions-so-far / Fog body).
- **Child ticket**: a ticket of the same folder, with the question in the body and `kind: research`, `prototype`, `grilling` or `task` in the frontmatter.
- **Frontier**: the tickets that are ready to start, the lowest number first.
- **Claim**: the same as **Start**.
- **Resolve**: write the answer under `## Answer`, set `status: implemented`, then add one line with a link to the Decisions-so-far of the map.

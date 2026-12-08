---
name: verify
description: Runs bounty-scout's read-only scout CLI against the live boards (comma, tinygrad, Tenstorrent, Expensify) with no model calls and checks it prints a ranked report.
---

## Needs

- Network, and `gh` logged in with the `read:project` scope
  (`gh auth refresh -s read:project`). Without the scope the comma adapter falls
  back to label search and says so under `## Warnings`.
- No install: the runtime is stdlib only. `uv sync --frozen` is for the tests.

## Run

There is no server. One read-only pass over the boards:

```sh
python3 scripts/scout.py --no-model
```

Expected, exit 0: a report starting `# bounty scout — <today>`, a summary line
`N bounties across 4 boards · … reachable · … claimable now`, the sections
`## MONEY` and `## SIGNAL` with one row per bounty, and a last line
`run log: runs/<date>-<time>.md`. Exit 1 with `every board failed to fetch`
means no network or no `gh` auth.

`--no-model` keeps it from calling Claude for effort estimates. The run writes
`state/seen.json`, `state/estimates.json` and `runs/`, all gitignored.

Offline, the argument parser and imports can still be checked:

```sh
python3 scripts/scout.py --help    # usage: scout.py [-h] [--all-hardware] [--json] [--no-model] [--new-only]
```

## Stop

Nothing to stop: the command exits on its own.

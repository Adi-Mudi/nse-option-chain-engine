# AGENTS.md - project loader (nse-option-chain-engine)

This file is the project loader plus project conventions. Every CLI auto-loads it.

## Read order

1. this file - project homes and project conventions
2. `/home/divakaran/.agents/AGENTS.md` - the ONE global rules document (v22.5.46, 18 rules). Authority for behavior.
3. `.fleet/config.json` - fleet slots, labels taxonomy, pipeline policy

Precedence: this file (project) over global rules for project-specific conventions. Rule changes happen in the global rules file with a version bump - never by forking rule text here.

## Project homes

| Home | Holds |
|---|---|
| `.IDE_Plans/` | plans, brainstorm, reports - born-JSON, gitignored |
| `docs/` | truth streams (`api_contract.json`, requirements) |
| `design/` | design artifacts - exactly ONE design file (see Design rules) |
| `src/` | backend code: communication, service, repository, scheduler, main, web |
| `tests/` | pytest suite |
| `store/` -> `db-store/` | SQLite projection (single-file invariant) |
| `.fleet/` | config.json only committed; registry/audit are runtime, gitignored |

## Design rules (project convention, decided 2026-12-12)

1. ONE DESIGN FILE - `design/` keeps exactly ONE design file at a time. Proper name: `nse_option_chain_design_v{N}.html`. No second design file lives beside it.
2. VERSION INSIDE - the design file carries its version inside the file: `<meta name="design-version" content="v{N}">`. The version travels with the file.
3. EXPORT REPLACES - before exporting a new design set into `design/`, remove the old export artifacts first, then export. Old and new exports never sit together.
4. VERSION BUMP - a design change bumps the version inside the same single file (v1 -> v2). Superseded design files are not kept as separate files.

## Tooling conventions

- Tests: `.venv/bin/python3 -m pytest tests -q` (48+ expected green)
- Commits need the venv on PATH for the pre-commit test gate: `PATH="$PWD/.venv/bin:$PATH" git commit ...`
- Run the app: `.venv/bin/python3 -m uvicorn main:app --app-dir src`
- Store gates: `store-projector --verify` and `store-gates --all --strict` (one mode per run)
- Browser opens: `xdg-open <path>` (system Chrome)

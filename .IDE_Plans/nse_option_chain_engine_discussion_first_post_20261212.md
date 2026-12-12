**Search-before-posting:** Swept this repository's Discussions + Issues (0 found) on 2026-12-12; classification: **NEW-DISCUSSION**. Community-wide recon recorded as G-items below.

## TL;DR

Build a Python backend that polls NSE's option-chain JSON API every 10s for NIFTY during market hours and stores the **live snapshot only in SQLite** (each poll replaces the previous state). Architecture: 3 layers — communication, service, repository. Execution: PM solo (MANUAL); frontend design later via agy + Stitch MCP.

## Problem

User needs live NSE option-chain data ([option-chain page](https://www.nseindia.in/option-chain)) queryable as a current snapshot. The page is JS-rendered; the data lives in a cookie-gated JSON API (`/api/option-chain-indices?symbol=NIFTY`). Repository is fresh — no code exists yet.

## Content (12-section DoR checklist)

1. **What is the issue** — maintainable backend engine: NSE option-chain → SQLite live snapshot, 3-layer design, API contract for the future frontend.
2. **Discussions held** — interview Q&A 2026-12-12: Q1 (output format), Q2 (layering), symbol scope, poll cadence, storage revisit (SQLite live-only), routing, API contract meaning.
3. **Confirmations made** — NIFTY only; 10s cadence; SQLite live snapshot only; MANUAL routing + agy/Stitch frontend design; API contract deliverable; public repo.
4. **Affected files** — none yet (greenfield).
5. **Impacted lines/areas** — none yet (greenfield).
6. **New modules/files** — `src/communication/nse_client.py`, `src/service/chain_service.py`, `src/repository/sqlite_repository.py`, `src/scheduler.py`, `src/main.py`, `pyproject.toml`, `tests/`.
7. **Architectural changes** — establish 3-layer structure from scratch.
8. **Module separation** — communication = HTTP only; service = parse/orchestrate; repository = SQLite I/O behind an interface.
9. **Current-vs-expected** — current: nothing; expected: running engine + API endpoint + one live SQLite snapshot.
10. **Technical considerations** — cookie warm-up, browser headers + Referer, throttle 1 req/3–5s, backoff on 401/403, market-hours gating, no third-party NSE libraries, cloud IPs often blocked, API contract shapes.
11. **Related references** — dev.to 2026 cookie-bypass method; `nsepython`/`nse` (reference only); NSE robots.txt disallows `/api/`.
12. **Acceptance criteria** — see Expected Output below.

## Change Spec (MANDATORY)

- **Files to MODIFY:** none (greenfield)
- **Files to CREATE:** `src/communication/nse_client.py`, `src/service/chain_service.py`, `src/repository/sqlite_repository.py`, `src/scheduler.py`, `src/main.py`, `pyproject.toml`, `tests/*`
- **Architecture action:** restructure (establish 3-layer)
- **Module affected:** all (new)

## Expected Output (MANDATORY)

- **Feature behaviour:** engine runs → every 10s in market hours replaces the live NIFTY snapshot in SQLite; `GET /chain/NIFTY` returns the latest snapshot JSON per the API contract.
- **Close evidence:** pytest green; SQLite query showing a single live snapshot after repeated polls; import-boundary proof; API contract section in the Stage 2 suite.
- **Acceptance criteria:**
  - Given market open, When scheduler runs, Then snapshots update every 10s ±1s.
  - Given 401 from API, When client retries, Then cookies re-warm before failure surfaces.
  - Given an existing live snapshot, When a new poll saves, Then old rows are replaced and only latest state is queryable.
  - Given the repository interface, When storage implementation changes, Then service and communication files stay unchanged.

## Test Requirements (MANDATORY)

- **Unit tests:** `test_cookie_warmup_sequence`, `test_backoff_on_401`, `test_parse_snapshot_schema`, `test_sqlite_upsert_replaces_live_rows`, `test_latest_snapshot_readable`, `test_layer_import_boundaries`, `test_market_hours_gate`
- **Integration tests:** `test_service_persists_snapshot_to_sqlite`, `test_client_against_mock_nse`, `test_api_matches_contract_schema`
- **E2E tests:** `test_mock_nse_server_full_cycle`, `test_poll_cycle_updates_live_snapshot`

## Change Impact Analysis (CIA) (MANDATORY)

- **Existing functions/components/modules/tests:** none (greenfield)
- **New or Modify:** CREATE new
- **Architecture change:** yes (3-layer established)
- **External dependencies affected:** fastapi, httpx, apscheduler, pydantic, sqlite3 (stdlib) (versions pinned at implementation)
- **Internal dependencies affected:** none
- **Risk level:** LOW
- **Rollback plan:** delete branch content; no existing users or data

## Decisions (D# — full ADR structure)

### D1: CSV as the current output format
- **Context:** User needs CSV now; storage may change later.
- **Options Considered:** CSV only | SQLite now | CSV behind repository interface
- **Choice:** CSV now behind a repository interface
- **Why:** User decision Q1 ("currently i need output in csv … will change future"); interface keeps a future DB swap cheap.
- **Consequences:**
  - *Positive:* immediate usable output; swappable storage.
  - *Negative:* CSV query limits at scale.
  - *Mitigation:* repository interface; swap to TimescaleDB later.
- **Status:** SUPERSEDED by D9 (2026-12-12)

### D2: Three-layer backend — communication, service, repository
- **Context:** User specified the layering explicitly (Q2).
- **Options Considered:** 3-layer as specified | single module | 4-layer with domain layer
- **Choice:** communication → service → repository, plus scheduler and FastAPI app as wiring shells
- **Why:** user decision; clean import direction; each layer testable alone.
- **Consequences:**
  - *Positive:* isolation, replaceable storage, clear ownership.
  - *Negative:* more files than a monolith.
  - *Mitigation:* import-boundary test enforces direction.
- **Status:** CONFIRMED (repository file amended by D9: `sqlite_repository.py`)

### D3: Symbol scope — NIFTY only
- **Context:** rate-limit risk scales with symbols polled.
- **Options Considered:** NIFTY only | all 4 indices | indices + equities
- **Choice:** NIFTY only
- **Why:** user answer; lowest ban risk; easy to extend later.
- **Consequences:**
  - *Positive:* ~1 request/10s; small state.
  - *Negative:* no BANKNIFTY data yet.
  - *Mitigation:* symbol list is config, not code.
- **Status:** CONFIRMED

### D4: Poll cadence — every 10 seconds in market hours
- **Context:** cadence trades freshness against ban risk.
- **Options Considered:** 3s | 5s | 10s | 60s
- **Choice:** 10 seconds, 09:15–15:30 IST trading days
- **Why:** user answer; safest community-tested rate.
- **Consequences:**
  - *Positive:* low throttle/ban exposure.
  - *Negative:* coarser OI-change tracking.
  - *Mitigation:* cadence is config; adjustable later.
- **Status:** CONFIRMED

### D5: Stack — Python 3.12 + FastAPI + httpx + APScheduler + Pydantic
- **Context:** JSON API target; no browser needed; async polling + HTTP API surface.
- **Options Considered:** FastAPI+httpx+APScheduler | Node.js+Express | Scrapy | Playwright primary
- **Choice:** Python 3.12 + FastAPI + httpx + APScheduler + Pydantic v2; Playwright fallback only
- **Why:** community consensus (G5): JSON path beats browser automation; FastAPI gives async + typed endpoints.
- **Consequences:**
  - *Positive:* small dependency set; strong typing; easy tests.
  - *Negative:* NSE endpoint changes still break clients.
  - *Mitigation:* config-pinned URLs; loud Pydantic validation errors (OP5).
- **Status:** CONFIRMED (2026-12-12, G1)

### D6: Own thin fetcher — no third-party NSE library dependency
- **Context:** libraries (`nsepython`, `nse`, `nsetools`, `nsepy`) break often; several projects are dead (G2, G3).
- **Options Considered:** own httpx client | wrap nsepython | wrap pypi nse | Playwright XHR intercept
- **Choice:** own httpx session client — cookie warm-up, Chrome headers + Referer, throttle, backoff
- **Why:** smallest failure surface; community-verified technique (G1); no unmaintained deps.
- **Consequences:**
  - *Positive:* full control; unit-testable against fixtures.
  - *Negative:* we maintain the client.
  - *Mitigation:* thin client (~1 module); fixtures recorded from live responses.
- **Status:** CONFIRMED (2026-12-12, G1)

### D7: CSV layout — one file per day per symbol
- **Context:** user left layout open ("currently use csv, will change future").
- **Options Considered:** file per day per symbol | one growing file | file per snapshot
- **Choice:** `data/{SYMBOL}_{YYYYMMDD}.csv`, header once, rows appended
- **Why:** simple rotation and cleanup; analysis-friendly; interim until DB swap.
- **Consequences:**
  - *Positive:* bounded file size; trivial daily archival.
  - *Negative:* cross-day queries need multi-file reads.
  - *Mitigation:* repository exposes a read API that concatenates days.
- **Status:** SUPERSEDED by D9 (2026-12-12)

### D8: Public GitHub repo + issue-first 5-stage flow
- **Context:** repository bootstrap needed; issue-first gate mandated.
- **Options Considered:** public repo | private repo | existing repo
- **Choice:** public repo `Adi-Mudi/nse-option-chain-engine`; issue-first pipeline
- **Why:** user chose "New public repo".
- **Consequences:**
  - *Positive:* transparent history; issue SSOT.
  - *Negative:* code publicly visible.
  - *Mitigation:* no secrets ever committed.
- **Status:** CONFIRMED

### D9: SQLite storage, live snapshot only
- **Context:** User revised storage after G1 approval: "we will store data in sqlite and live snapshot only".
- **Options Considered:** SQLite live-only | SQLite with history | CSV (D1) | TimescaleDB
- **Choice:** SQLite; each poll replaces the previous state — only the current live snapshot is readable
- **Why:** single current-state store; simplest queries for a live view; no history growth.
- **Consequences:**
  - *Positive:* trivial "latest chain" reads; tiny DB; stdlib sqlite3.
  - *Negative:* no intraday history for backtest/analysis.
  - *Mitigation:* repository interface allows a history mode or DB engine swap later.
- **Status:** CONFIRMED (2026-12-12) — supersedes D1 and D7; amends D2 file list (`csv_repository.py` → `sqlite_repository.py`)

### D10: Execution routing — MANUAL with agy frontend-design exception
- **Context:** User routing answer: "you take care backend and dispatch agy cli for froned design ask to use stitch mcp … no need to use other agent".
- **Options Considered:** PM full pipeline with workers | MANUAL solo | MANUAL solo + agy for frontend design
- **Choice:** MANUAL: PM implements backend alone; frontend design dispatched to agy CLI using Stitch MCP; no other agent spawns
- **Why:** user decision; single-author backend, external design pass only where requested.
- **Consequences:**
  - *Positive:* no coordination overhead; fast iteration.
  - *Negative:* no reviewer gates (rules/tests/scope gates still apply).
  - *Mitigation:* test gate + user checkpoints at stage boundaries.
- **Status:** CONFIRMED (2026-12-12)

### D11: API contract planned for backend-to-frontend communication
- **Context:** User clarified "plan for contact for communication" = API contract.
- **Options Considered:** contract in Stage 2 suite | contract later at frontend start | no contract
- **Choice:** Define endpoints + JSON shapes in the Stage 2 spec suite; contract feeds backend API and the agy/Stitch frontend brief
- **Why:** typed contract keeps backend and frontend independently buildable.
- **Consequences:**
  - *Positive:* single source for endpoint shapes; matches Pydantic models.
  - *Negative:* contract must be kept in sync with implementation.
  - *Mitigation:* contract tests (`test_api_matches_contract_schema`).
- **Status:** CONFIRMED (2026-12-12)

## The ask

~~Approve/lock decisions D1–D8 (G1) and confirm routing.~~ — **answered 2026-12-12: G1 approved; routing = MANUAL + agy/Stitch; D9–D11 added; brainstorm LOCKED v1.1.**

## Open points (OP#)

- **OP1** — deployment host: local Indian IP vs cloud (cloud often blocked) — OPEN, non-blocking; default: decide at Stage 5.
- **OP2** — compliance: NSE terms restrict automated `/api/`; production trading → broker API — OPEN, non-blocking; default: personal/analysis use now.
- **OP3** — derived metrics (PCR, max pain) in v1? — OPEN, non-blocking; default: raw fields only in v1.
- **OP4** — expiry scope: full chain vs nearest expiry per snapshot — OPEN, non-blocking; default: store full chain, filter later.
- **OP5** — endpoint-drift alerting — OPEN, non-blocking; default: loud Pydantic validation errors.

## Links (source + DB only)

- Source: https://github.com/Adi-Mudi/nse-option-chain-engine
- DB: not yet projected (Stage 2 DOCUMENT)

## Change log (append-only dated entries)

- 2026-12-12 — v1.0 first post; D1–D4/D8 CONFIRMED, D5–D7 PENDING; AUDIT-1 PROCEED; sweep NEW-DISCUSSION.
- 2026-12-12 — v1.1 G1 approval round (ONE consolidated update): D5/D6 → CONFIRMED; D1/D7 → SUPERSEDED by new D9 (SQLite live-only); D10 (MANUAL + agy/Stitch routing) and D11 (API contract) added CONFIRMED; Change Spec/Expected Output/Test Requirements refreshed to `sqlite_repository.py`; routing recorded in header.

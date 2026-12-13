# NSE Live Option-Chain Engine

Scrapes the NSE option chain every 10 seconds during market hours, stores the latest
live snapshot in SQLite, and serves a dashboard with the full chain plus KPI row
(PCR, max pain, support/resistance, ATM straddle, ATM IV, OI totals, expiry).

## Install (one command)

```bash
curl -fsSL https://raw.githubusercontent.com/Adi-Mudi/nse-option-chain-engine/dev/install.sh | bash
```

Alternative (clone first):

```bash
git clone https://github.com/Adi-Mudi/nse-option-chain-engine.git && cd nse-option-chain-engine && ./install.sh
```

Requirements: `git`, Python 3.12+, internet access to `nseindia.in` (Indian IP works best).

## Run

```bash
./scripts/start.sh     # start  -> http://127.0.0.1:8000
./scripts/status.sh    # status
./scripts/stop.sh      # stop
```

## What you get

- **Fetcher** — two tiers: curl_cffi (Chrome TLS fingerprint), Chromium fallback
- **Storage** — SQLite, latest live snapshot only (each poll replaces the previous)
- **API** — `GET /chain/NIFTY` per [`docs/api_contract.json`](docs/api_contract.json) v1.0
- **Dashboard** — 11-parameter chain table, KPI top row, Start/Stop engine controls
- **Engine control** — `POST /engine/start`, `POST /engine/stop`, `GET /engine/status`

## Tests

```bash
.venv/bin/python3 -m pytest tests -q
```

## Behavior

- Market hours (Mon–Fri 09:15–15:30 IST): live poll every 10s
- Off-hours: one startup fetch stores the last session's data
- Design record: `design/nse_option_chain_design_v3.html`

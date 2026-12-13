from datetime import datetime

from fastapi.testclient import TestClient

from main import app
from repository.sqlite_repository import SqliteRepository
from service.chain_service import ChainRow, OptionLeg, Snapshot

TS = datetime(2026, 12, 12, 10, 30, 0)


def make_snapshot():
    leg_ce = OptionLeg(
        ltp=120.5, oi=1542300, oi_change=23400, iv=12.4, volume=452100,
        bid_price=120.35, ask_price=120.65, bid_qty=75, ask_qty=50,
    )
    leg_pe = OptionLeg(
        ltp=95.2, oi=1893100, oi_change=-12300, iv=13.1, volume=398400,
        bid_price=95.0, ask_price=95.4, bid_qty=100, ask_qty=125,
    )
    row = ChainRow(strike=24800, expiry="18-Dec-2026", ce=leg_ce, pe=leg_pe)
    return Snapshot(symbol="NIFTY", spot=24850.25, fetched_at=TS, chain=[row])


def client_with_snapshot():
    repo = SqliteRepository(":memory:")
    repo.save(make_snapshot())
    app.state.repository = repo
    return TestClient(app)


def client_without_snapshot():
    app.state.repository = SqliteRepository(":memory:")
    return TestClient(app)


def test_latest_before_first_snapshot_returns_503():
    with client_without_snapshot() as client:
        resp = client.get("/chain/NIFTY")
    assert resp.status_code == 503


def test_latest_after_snapshot_returns_200():
    with client_with_snapshot() as client:
        resp = client.get("/chain/NIFTY")
    assert resp.status_code == 200
    body = resp.json()
    assert body["symbol"] == "NIFTY"
    assert body["spot"] == 24850.25
    assert len(body["chain"]) == 1


def test_unknown_symbol_returns_404():
    with client_with_snapshot() as client:
        resp = client.get("/chain/BANKNIFTY")
    assert resp.status_code == 404


def test_response_validates_against_contract_schema():
    from service.chain_service import Snapshot as Contract

    with client_with_snapshot() as client:
        body = client.get("/chain/NIFTY").json()
    parsed = Contract.model_validate(body)
    assert parsed.chain[0].ce.ltp == 120.5
    assert parsed.chain[0].ce.oi_change == 23400
    assert parsed.chain[0].pe.oi_change == -12300
    assert parsed.chain[0].ce.bid_price == 120.35
    assert parsed.chain[0].ce.ask_qty == 50
    assert parsed.chain[0].pe.bid_qty == 100


def test_response_carries_fetched_at():
    with client_with_snapshot() as client:
        body = client.get("/chain/NIFTY").json()
    assert body["fetched_at"].startswith("2026-12-12T10:30:00")


def test_chain_rows_sorted_by_strike():
    repo = SqliteRepository(":memory:")
    rows = [
        ChainRow(strike=s, expiry="18-Dec-2026", ce=None, pe=None)
        for s in (24900, 24800, 25000)
    ]
    repo.save(
        Snapshot(symbol="NIFTY", spot=1.0, fetched_at=TS, chain=rows)
    )
    app.state.repository = repo
    with TestClient(app) as client:
        body = client.get("/chain/NIFTY").json()
    strikes = [r["strike"] for r in body["chain"]]
    assert strikes == sorted(strikes)


def test_dashboard_served_at_root():
    with TestClient(app) as client:
        resp = client.get("/")
    assert resp.status_code == 200
    assert "NSE OPTION CHAIN" in resp.text
    assert "/chain/NIFTY" in resp.text
    assert "PCR (OI)" in resp.text
    assert "Max Pain" in resp.text
    assert "ATM Straddle" in resp.text
    assert "kpi-row" in resp.text


def test_engine_status_endpoint():
    with TestClient(app) as client:
        resp = client.get("/engine/status")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] in ("running", "stopped")
    assert isinstance(body["market_open"], bool)


def test_engine_stop_and_start_roundtrip():
    with TestClient(app) as client:
        stopped = client.post("/engine/stop").json()
        assert stopped["status"] == "stopped"
        running = client.post("/engine/start").json()
        assert running["status"] == "running"
        final = client.get("/engine/status").json()
        assert final["status"] == "running"


def test_dashboard_has_engine_controls():
    with TestClient(app) as client:
        resp = client.get("/")
    assert "btn-engine-start" in resp.text
    assert "btn-engine-stop" in resp.text
    assert "/engine/status" in resp.text

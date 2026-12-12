import asyncio
from datetime import datetime

from fastapi.testclient import TestClient

from communication.nse_client import NSEClient
from main import app
from repository.sqlite_repository import SqliteRepository
from service.chain_service import ChainService
from tests.fakes import CHAIN_OK, CONTRACT_INFO, FakeResponse, FakeSession

TS = datetime(2026, 12, 12, 14, 0, 0)


def responder(url, params, headers):
    if "contract-info" in url:
        return FakeResponse(200, CONTRACT_INFO)
    if url.endswith("/"):
        return FakeResponse(200, {"ok": True})
    return FakeResponse(200, CHAIN_OK)


def test_mock_nse_server_full_cycle(tmp_path):
    session = FakeSession(responder)
    client = NSEClient(throttle_seconds=0.0, session_factory=lambda: session)
    repository = SqliteRepository(tmp_path / "e2e.db")
    service = ChainService(client=client, repository=repository)
    snapshot = asyncio.run(service.poll_once(TS))
    assert snapshot.spot == 24850.25
    app.state.repository = repository
    with TestClient(app) as api:
        resp = api.get("/chain/NIFTY")
    assert resp.status_code == 200
    body = resp.json()
    assert body["spot"] == 24850.25
    assert [row["strike"] for row in body["chain"]] == [24800]
    assert body["chain"][0]["ce"]["oi"] == 1542300
    assert body["chain"][0]["ce"]["bid_price"] == 120.35
    assert body["chain"][0]["ce"]["ask_qty"] == 50


def test_second_poll_replaces_live_state(tmp_path):
    session = FakeSession(responder)
    client = NSEClient(throttle_seconds=0.0, session_factory=lambda: session)
    repository = SqliteRepository(tmp_path / "e2e2.db")
    service = ChainService(client=client, repository=repository)
    asyncio.run(service.poll_once(TS))
    first = repository.get_latest("NIFTY")
    asyncio.run(service.poll_once(TS))
    second = repository.get_latest("NIFTY")
    assert len(first.chain) == 1
    assert len(second.chain) == 1
    assert second.fetched_at == TS

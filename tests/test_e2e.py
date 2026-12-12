import asyncio
from datetime import datetime

import httpx
from fastapi.testclient import TestClient

from communication.nse_client import NSEClient
from main import app
from repository.sqlite_repository import SqliteRepository
from service.chain_service import ChainService

TS = datetime(2026, 12, 12, 14, 0, 0)
HOME = "https://www.nseindia.com"
PAYLOAD = {
    "records": {
        "underlyingValue": 24850.25,
        "data": [
            {
                "strikePrice": 24800,
                "expiryDate": "18-Dec-2026",
                "CE": {
                    "lastPrice": 120.5,
                    "openInterest": 1542300,
                    "changeinOpenInterest": 23400,
                    "impliedVolatility": 12.4,
                    "totalTradedVolume": 452100,
                    "bidprice": 120.35,
                    "askPrice": 120.65,
                    "bidQty": 75,
                    "askQty": 50,
                },
                "PE": {
                    "lastPrice": 95.2,
                    "openInterest": 1893100,
                    "changeinOpenInterest": -12300,
                    "impliedVolatility": 13.1,
                    "totalTradedVolume": 398400,
                    "bidprice": 95.0,
                    "askPrice": 95.4,
                    "bidQty": 100,
                    "askQty": 125,
                },
            },
            {
                "strikePrice": 24900,
                "expiryDate": "18-Dec-2026",
                "CE": {
                    "lastPrice": 55.0,
                    "openInterest": 900000,
                    "changeinOpenInterest": -5000,
                    "impliedVolatility": 11.8,
                    "totalTradedVolume": 210000,
                },
                "PE": {
                    "lastPrice": 140.0,
                    "openInterest": 700000,
                    "changeinOpenInterest": 8000,
                    "impliedVolatility": 12.9,
                    "totalTradedVolume": 150000,
                },
            },
        ],
    }
}


def handler(request):
    if request.url.path == "/":
        return httpx.Response(
            200, json={"ok": True}, headers={"Set-Cookie": "nsit=abc; Path=/"}
        )
    return httpx.Response(200, json=PAYLOAD)


def test_mock_nse_server_full_cycle(tmp_path):
    client = NSEClient(
        base_url=HOME, throttle_seconds=0.0, transport=httpx.MockTransport(handler)
    )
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
    assert [row["strike"] for row in body["chain"]] == [24800, 24900]
    assert body["chain"][0]["ce"]["oi"] == 1542300
    assert body["chain"][0]["ce"]["bid_price"] == 120.35
    assert body["chain"][0]["ce"]["ask_qty"] == 50
    assert body["chain"][1]["pe"]["oi_change"] == 8000


def test_second_poll_replaces_live_state(tmp_path):
    client = NSEClient(
        base_url=HOME, throttle_seconds=0.0, transport=httpx.MockTransport(handler)
    )
    repository = SqliteRepository(tmp_path / "e2e2.db")
    service = ChainService(client=client, repository=repository)
    asyncio.run(service.poll_once(TS))
    first = repository.get_latest("NIFTY")
    asyncio.run(service.poll_once(TS))
    second = repository.get_latest("NIFTY")
    assert len(first.chain) == 2
    assert len(second.chain) == 2
    assert second.fetched_at == TS

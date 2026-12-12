from datetime import datetime

import pytest

from service.chain_service import (
    DEFAULT_SYMBOL,
    ChainRow,
    ChainService,
    OptionLeg,
    Snapshot,
    SnapshotSchemaError,
    parse_snapshot,
)

RAW = {
    "records": {
        "underlyingValue": 24850.25,
        "expiryDates": ["18-Dec-2026", "25-Dec-2026"],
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
                "PE": {
                    "lastPrice": 40.1,
                    "openInterest": 500000,
                    "changeinOpenInterest": 1000,
                    "impliedVolatility": 11.0,
                    "totalTradedVolume": 90000,
                },
            },
        ],
    }
}

TS = datetime(2026, 12, 12, 10, 30, 0)


def test_default_symbol_is_nifty():
    assert DEFAULT_SYMBOL == "NIFTY"


def test_parse_snapshot_happy_path():
    snap = parse_snapshot(RAW, "NIFTY", TS)
    assert snap.symbol == "NIFTY"
    assert snap.spot == 24850.25
    assert snap.fetched_at == TS
    assert len(snap.chain) == 2
    first = snap.chain[0]
    assert first.strike == 24800
    assert first.ce.ltp == 120.5
    assert first.ce.oi == 1542300
    assert first.ce.oi_change == 23400
    assert first.ce.iv == 12.4
    assert first.ce.volume == 452100
    assert first.ce.bid_price == 120.35
    assert first.ce.ask_price == 120.65
    assert first.ce.bid_qty == 75
    assert first.ce.ask_qty == 50
    assert first.pe.ltp == 95.2
    assert first.pe.bid_price == 95.0
    assert first.pe.ask_qty == 125


def test_parse_snapshot_sorts_rows_by_strike():
    snap = parse_snapshot(RAW, "NIFTY", TS)
    strikes = [row.strike for row in snap.chain]
    assert strikes == sorted(strikes)


def test_parse_snapshot_missing_underlying_raises():
    broken = {"records": {"data": []}}
    with pytest.raises(SnapshotSchemaError):
        parse_snapshot(broken, "NIFTY", TS)


def test_parse_snapshot_missing_data_raises():
    broken = {"records": {"underlyingValue": 100.0}}
    with pytest.raises(SnapshotSchemaError):
        parse_snapshot(broken, "NIFTY", TS)


def test_parse_snapshot_missing_records_raises():
    with pytest.raises(SnapshotSchemaError):
        parse_snapshot({}, "NIFTY", TS)


def test_parse_snapshot_strike_without_ce_keeps_pe():
    snap = parse_snapshot(RAW, "NIFTY", TS)
    row = next(r for r in snap.chain if r.strike == 24900)
    assert row.ce is None
    assert row.pe is not None
    assert row.pe.ltp == 40.1


def test_parse_snapshot_preserves_expiry():
    snap = parse_snapshot(RAW, "NIFTY", TS)
    assert all(row.expiry == "18-Dec-2026" for row in snap.chain)


def test_leg_model_accepts_none_fields():
    leg = OptionLeg(ltp=None, oi=None, oi_change=None, iv=None, volume=None)
    assert leg.ltp is None


def test_chain_row_requires_strike_and_expiry():
    with pytest.raises(Exception):
        ChainRow(strike=1)
    with pytest.raises(Exception):
        ChainRow(expiry="18-Dec-2026")


def test_snapshot_json_round_trip():
    snap = parse_snapshot(RAW, "NIFTY", TS)
    again = Snapshot.model_validate_json(snap.model_dump_json())
    assert again.spot == snap.spot
    assert len(again.chain) == len(snap.chain)


class FakeClient:
    def __init__(self, payload):
        self.payload = payload
        self.symbols = []

    async def fetch_option_chain(self, symbol):
        self.symbols.append(symbol)
        return self.payload


class FakeRepository:
    def __init__(self):
        self.saved = []

    def save(self, snapshot):
        self.saved.append(snapshot)

    def get_latest(self, symbol):
        return self.saved[-1] if self.saved else None


def test_service_poll_once_fetches_parses_saves():
    import asyncio

    client = FakeClient(RAW)
    repo = FakeRepository()
    service = ChainService(client=client, repository=repo)
    snap = asyncio.run(service.poll_once(TS))
    assert client.symbols == ["NIFTY"]
    assert len(repo.saved) == 1
    assert snap.spot == 24850.25
    assert snap.fetched_at == TS


def test_service_uses_custom_symbol():
    import asyncio

    client = FakeClient(RAW)
    repo = FakeRepository()
    service = ChainService(client=client, repository=repo, symbol="BANKNIFTY")
    asyncio.run(service.poll_once(TS))
    assert client.symbols == ["BANKNIFTY"]


def test_parse_snapshot_v3_row_with_expiry_array():
    raw = {
        "records": {
            "underlyingValue": 25921.8,
            "data": [
                {
                    "strikePrice": 25900,
                    "expiryDates": ["15-Dec-2026"],
                    "CE": {
                        "lastPrice": 101.2,
                        "openInterest": 1000,
                        "changeinOpenInterest": 10,
                        "impliedVolatility": 11.0,
                        "totalTradedVolume": 500,
                        "buyPrice1": 101.0,
                        "sellPrice1": 101.4,
                        "buyQuantity1": 12,
                        "sellQuantity1": 8,
                    },
                    "PE": {"lastPrice": 90.0, "openInterest": 900},
                }
            ],
        }
    }
    snap = parse_snapshot(raw, "NIFTY", TS)
    row = snap.chain[0]
    assert row.expiry == "15-Dec-2026"
    assert row.ce.bid_price == 101.0
    assert row.ce.ask_qty == 8
    assert row.pe.ltp == 90.0

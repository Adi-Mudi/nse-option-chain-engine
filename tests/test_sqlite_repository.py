from datetime import datetime

from repository.sqlite_repository import SqliteRepository
from service.chain_service import ChainRow, OptionLeg, Snapshot

TS1 = datetime(2026, 12, 12, 10, 30, 0)
TS2 = datetime(2026, 12, 12, 10, 30, 10)


def leg(ltp):
    return OptionLeg(
        ltp=ltp, oi=100, oi_change=1, iv=12.0, volume=1000,
        bid_price=99.5, ask_price=100.5, bid_qty=10, ask_qty=20,
    )


def snap(symbol, spot, ts, strikes):
    rows = [
        ChainRow(strike=s, expiry="18-Dec-2026", ce=leg(1.0), pe=leg(2.0))
        for s in strikes
    ]
    return Snapshot(symbol=symbol, spot=spot, fetched_at=ts, chain=rows)


def test_save_then_get_latest_round_trip(tmp_path):
    repo = SqliteRepository(tmp_path / "live.db")
    repo.save(snap("NIFTY", 24850.25, TS1, [24800, 24900]))
    got = repo.get_latest("NIFTY")
    assert got is not None
    assert got.spot == 24850.25
    assert got.fetched_at == TS1
    assert [r.strike for r in got.chain] == [24800, 24900]
    assert got.chain[0].ce.ltp == 1.0
    assert got.chain[0].ce.bid_price == 99.5
    assert got.chain[0].ce.ask_price == 100.5
    assert got.chain[0].ce.bid_qty == 10
    assert got.chain[0].pe.ask_qty == 20


def test_second_save_replaces_live_rows(tmp_path):
    repo = SqliteRepository(tmp_path / "live.db")
    repo.save(snap("NIFTY", 24850.25, TS1, [24800, 24900]))
    repo.save(snap("NIFTY", 24860.0, TS2, [25000]))
    got = repo.get_latest("NIFTY")
    assert got.spot == 24860.0
    assert got.fetched_at == TS2
    assert [r.strike for r in got.chain] == [25000]


def test_get_latest_before_any_save_returns_none(tmp_path):
    repo = SqliteRepository(tmp_path / "live.db")
    assert repo.get_latest("NIFTY") is None


def test_symbols_are_isolated(tmp_path):
    repo = SqliteRepository(tmp_path / "live.db")
    repo.save(snap("NIFTY", 24850.25, TS1, [24800]))
    assert repo.get_latest("BANKNIFTY") is None


def test_fetched_at_preserved_across_replace(tmp_path):
    repo = SqliteRepository(tmp_path / "live.db")
    repo.save(snap("NIFTY", 100.0, TS1, [1]))
    repo.save(snap("NIFTY", 200.0, TS2, [2]))
    got = repo.get_latest("NIFTY")
    assert got.fetched_at == TS2
    assert got.spot == 200.0


def test_chain_empty_snapshot_round_trip(tmp_path):
    repo = SqliteRepository(tmp_path / "live.db")
    empty = Snapshot(symbol="NIFTY", spot=1.0, fetched_at=TS1, chain=[])
    repo.save(empty)
    got = repo.get_latest("NIFTY")
    assert got.chain == []
    assert got.spot == 1.0

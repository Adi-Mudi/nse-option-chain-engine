import sqlite3
import threading
from datetime import datetime

from service.chain_service import ChainRow, OptionLeg, Snapshot


def _field(leg, name):
    if leg is None:
        return None
    return getattr(leg, name)


def _leg(ltp, oi, oi_change, iv, volume, bid_price, ask_price, bid_qty, ask_qty):
    values = (ltp, oi, oi_change, iv, volume, bid_price, ask_price, bid_qty, ask_qty)
    if all(value is None for value in values):
        return None
    return OptionLeg(
        ltp=ltp,
        oi=oi,
        oi_change=oi_change,
        iv=iv,
        volume=volume,
        bid_price=bid_price,
        ask_price=ask_price,
        bid_qty=bid_qty,
        ask_qty=ask_qty,
    )


class SqliteRepository:
    def __init__(self, db_path):
        self.db_path = str(db_path)
        self._conn = sqlite3.connect(self.db_path, check_same_thread=False)
        self._lock = threading.Lock()
        self._init_db()

    def _init_db(self):
        with self._lock, self._conn:
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS live_meta (
                    symbol TEXT PRIMARY KEY,
                    spot REAL NOT NULL,
                    fetched_at TEXT NOT NULL
                )
                """
            )
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS live_chain (
                    symbol TEXT NOT NULL,
                    strike REAL NOT NULL,
                    expiry TEXT NOT NULL,
                    ce_ltp REAL,
                    ce_oi INTEGER,
                    ce_oi_change INTEGER,
                    ce_iv REAL,
                    ce_volume INTEGER,
                    pe_ltp REAL,
                    pe_oi INTEGER,
                    pe_oi_change INTEGER,
                    pe_iv REAL,
                    pe_volume INTEGER
                )
                """
            )
            existing = {
                row[1]
                for row in self._conn.execute("PRAGMA table_info(live_chain)")
            }
            for column in (
                "ce_bid_price",
                "ce_ask_price",
                "ce_bid_qty",
                "ce_ask_qty",
                "pe_bid_price",
                "pe_ask_price",
                "pe_bid_qty",
                "pe_ask_qty",
            ):
                if column not in existing:
                    self._conn.execute(
                        f"ALTER TABLE live_chain ADD COLUMN {column} REAL"
                    )

    def save(self, snapshot):
        with self._lock, self._conn:
            self._conn.execute(
                "DELETE FROM live_meta WHERE symbol = ?", (snapshot.symbol,)
            )
            self._conn.execute(
                "DELETE FROM live_chain WHERE symbol = ?", (snapshot.symbol,)
            )
            self._conn.execute(
                "INSERT INTO live_meta (symbol, spot, fetched_at) VALUES (?, ?, ?)",
                (snapshot.symbol, snapshot.spot, snapshot.fetched_at.isoformat()),
            )
            for row in snapshot.chain:
                self._conn.execute(
                    """
                    INSERT INTO live_chain
                        (symbol, strike, expiry,
                         ce_ltp, ce_oi, ce_oi_change, ce_iv, ce_volume,
                         pe_ltp, pe_oi, pe_oi_change, pe_iv, pe_volume,
                         ce_bid_price, ce_ask_price, ce_bid_qty, ce_ask_qty,
                         pe_bid_price, pe_ask_price, pe_bid_qty, pe_ask_qty)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?,
                            ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        snapshot.symbol,
                        row.strike,
                        row.expiry,
                        _field(row.ce, "ltp"),
                        _field(row.ce, "oi"),
                        _field(row.ce, "oi_change"),
                        _field(row.ce, "iv"),
                        _field(row.ce, "volume"),
                        _field(row.pe, "ltp"),
                        _field(row.pe, "oi"),
                        _field(row.pe, "oi_change"),
                        _field(row.pe, "iv"),
                        _field(row.pe, "volume"),
                        _field(row.ce, "bid_price"),
                        _field(row.ce, "ask_price"),
                        _field(row.ce, "bid_qty"),
                        _field(row.ce, "ask_qty"),
                        _field(row.pe, "bid_price"),
                        _field(row.pe, "ask_price"),
                        _field(row.pe, "bid_qty"),
                        _field(row.pe, "ask_qty"),
                    ),
                )

    def get_latest(self, symbol):
        with self._lock:
            meta = self._conn.execute(
                "SELECT spot, fetched_at FROM live_meta WHERE symbol = ?",
                (symbol,),
            ).fetchone()
            if meta is None:
                return None
            cursor = self._conn.execute(
                """
                SELECT strike, expiry,
                       ce_ltp, ce_oi, ce_oi_change, ce_iv, ce_volume,
                       pe_ltp, pe_oi, pe_oi_change, pe_iv, pe_volume,
                       ce_bid_price, ce_ask_price, ce_bid_qty, ce_ask_qty,
                       pe_bid_price, pe_ask_price, pe_bid_qty, pe_ask_qty
                FROM live_chain WHERE symbol = ? ORDER BY strike
                """,
                (symbol,),
            )
            rows = []
            for record in cursor.fetchall():
                rows.append(
                    ChainRow(
                        strike=record[0],
                        expiry=record[1],
                        ce=_leg(record[2], record[3], record[4], record[5], record[6],
                                record[12], record[13], record[14], record[15]),
                        pe=_leg(record[7], record[8], record[9], record[10], record[11],
                                record[16], record[17], record[18], record[19]),
                    )
                )
            return Snapshot(
                symbol=symbol,
                spot=meta[0],
                fetched_at=datetime.fromisoformat(meta[1]),
                chain=rows,
            )

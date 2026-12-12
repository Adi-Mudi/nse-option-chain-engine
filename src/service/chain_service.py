from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field

DEFAULT_SYMBOL = "NIFTY"


class SnapshotSchemaError(Exception):
    pass


class OptionLeg(BaseModel):
    ltp: Optional[float] = None
    oi: Optional[int] = None
    oi_change: Optional[int] = None
    iv: Optional[float] = None
    volume: Optional[int] = None
    bid_price: Optional[float] = None
    ask_price: Optional[float] = None
    bid_qty: Optional[int] = None
    ask_qty: Optional[int] = None


class ChainRow(BaseModel):
    strike: float
    expiry: str
    ce: Optional[OptionLeg] = None
    pe: Optional[OptionLeg] = None


class Snapshot(BaseModel):
    symbol: str
    spot: float
    fetched_at: datetime
    chain: list[ChainRow] = Field(default_factory=list)


def _leg_from(raw):
    if not raw:
        return None
    return OptionLeg(
        ltp=raw.get("lastPrice"),
        oi=raw.get("openInterest"),
        oi_change=raw.get("changeinOpenInterest"),
        iv=raw.get("impliedVolatility"),
        volume=raw.get("totalTradedVolume"),
        bid_price=raw.get("buyPrice1", raw.get("bidprice")),
        ask_price=raw.get("sellPrice1", raw.get("askPrice")),
        bid_qty=raw.get("buyQuantity1", raw.get("bidQty")),
        ask_qty=raw.get("sellQuantity1", raw.get("askQty")),
    )


def parse_snapshot(raw, symbol, fetched_at):
    records = raw.get("records") if isinstance(raw, dict) else None
    if not isinstance(records, dict):
        raise SnapshotSchemaError("missing records object")
    if "underlyingValue" not in records:
        raise SnapshotSchemaError("missing underlyingValue")
    data = records.get("data")
    if not isinstance(data, list):
        raise SnapshotSchemaError("missing data list")
    rows = []
    for item in data:
        if not isinstance(item, dict):
            raise SnapshotSchemaError("row is not an object")
        if "strikePrice" not in item:
            raise SnapshotSchemaError("row missing strikePrice")
        expiry = item.get("expiryDate")
        if expiry is None:
            leg_expiry = (item.get("CE") or item.get("PE") or {}).get("expiryDate")
            dates = item.get("expiryDates")
            if leg_expiry:
                expiry = leg_expiry
            elif isinstance(dates, list) and dates:
                expiry = dates[0]
        if expiry is None:
            raise SnapshotSchemaError("row missing expiryDate")
        rows.append(
            ChainRow(
                strike=item["strikePrice"],
                expiry=expiry,
                ce=_leg_from(item.get("CE")),
                pe=_leg_from(item.get("PE")),
            )
        )
    rows.sort(key=lambda row: row.strike)
    return Snapshot(
        symbol=symbol,
        spot=float(records["underlyingValue"]),
        fetched_at=fetched_at,
        chain=rows,
    )


class ChainService:
    def __init__(self, client, repository, symbol=DEFAULT_SYMBOL):
        self.client = client
        self.repository = repository
        self.symbol = symbol

    async def poll_once(self, fetched_at):
        raw = await self.client.fetch_option_chain(self.symbol)
        snapshot = parse_snapshot(raw, self.symbol, fetched_at)
        self.repository.save(snapshot)
        return snapshot

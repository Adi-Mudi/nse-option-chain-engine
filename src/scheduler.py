from datetime import datetime, time

POLL_INTERVAL_SECONDS = 10
MARKET_OPEN = time(9, 15)
MARKET_CLOSE = time(15, 30)


def market_hours_gate(now: datetime) -> bool:
    if now.weekday() >= 5:
        return False
    return MARKET_OPEN <= now.time() < MARKET_CLOSE

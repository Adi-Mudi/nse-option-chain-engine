from datetime import datetime

from scheduler import POLL_INTERVAL_SECONDS, market_hours_gate


def test_poll_interval_is_ten_seconds():
    assert POLL_INTERVAL_SECONDS == 10


def test_gate_open_at_market_start():
    assert market_hours_gate(datetime(2026, 12, 11, 9, 15, 0)) is True


def test_gate_closed_one_minute_before_open():
    assert market_hours_gate(datetime(2026, 12, 11, 9, 14, 59)) is False


def test_gate_open_just_before_close():
    assert market_hours_gate(datetime(2026, 12, 11, 15, 29, 59)) is True


def test_gate_closed_at_close():
    assert market_hours_gate(datetime(2026, 12, 11, 15, 30, 0)) is False


def test_gate_open_midday():
    assert market_hours_gate(datetime(2026, 12, 11, 12, 0, 0)) is True


def test_gate_closed_saturday():
    assert market_hours_gate(datetime(2026, 12, 12, 10, 0, 0)) is False


def test_gate_closed_sunday():
    assert market_hours_gate(datetime(2026, 12, 13, 10, 0, 0)) is False


def test_gate_open_regular_weekday():
    assert market_hours_gate(datetime(2026, 12, 11, 14, 0, 0)) is True

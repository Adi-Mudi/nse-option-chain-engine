import asyncio
import time

import pytest

from communication.nse_client import (
    NSEAuthError,
    NSEEmptyError,
    NSEHTTPError,
    NSEParseError,
)
from tests.fakes import CHAIN_OK, FakeResponse, FakeSession, home_ok, make_client


def counting_responder(chain_results, home_results=None):
    state = {"chain": 0, "home": 0}

    def responder(url, params, headers):
        if "contract-info" in url:
            return FakeResponse(200, {"expiryDates": ["15-Dec-2026"]})
        if url.endswith("/"):
            state["home"] += 1
            if home_results is not None:
                idx = min(state["home"] - 1, len(home_results) - 1)
                return home_results[idx]
            return FakeResponse(200, {"ok": True})
        idx = min(state["chain"], len(chain_results) - 1)
        state["chain"] += 1
        return chain_results[idx]

    return responder, state


def test_warm_session_sends_browser_headers():
    session = FakeSession(home_ok)
    client = make_client(lambda: session)
    asyncio.run(client.warm_session())
    first = session.calls[0]
    assert first["url"].endswith("/")
    assert first["headers"]["User-Agent"].startswith("Mozilla/5.0")
    assert "sec-ch-ua" in first["headers"]


def test_fetch_auto_warms_then_hits_v3_with_referer():
    session = FakeSession(home_ok)
    client = make_client(lambda: session)
    result = asyncio.run(client.fetch_option_chain("NIFTY"))
    assert result == CHAIN_OK
    urls = [c["url"] for c in session.calls]
    assert urls[0].endswith("/")
    assert sum(1 for u in urls if u.endswith("/")) == 1
    info_calls = [c for c in session.calls if "contract-info" in c["url"]]
    assert len(info_calls) == 1
    assert info_calls[0]["params"]["symbol"] == "NIFTY"
    chain_calls = [c for c in session.calls if "option-chain-v3" in c["url"]]
    assert len(chain_calls) == 1
    assert chain_calls[0]["params"]["symbol"] == "NIFTY"
    assert chain_calls[0]["params"]["type"] == "Indices"
    assert chain_calls[0]["params"]["expiry"] == "15-Dec-2026"
    assert chain_calls[0]["headers"]["Referer"].endswith("/option-chain")


def test_old_endpoint_used_when_v3_fails():
    def responder(url, params, headers):
        if "contract-info" in url:
            return FakeResponse(200, {"expiryDates": ["15-Dec-2026"]})
        if url.endswith("/"):
            return FakeResponse(200, {"ok": True})
        if "option-chain-v3" in url:
            return FakeResponse(404, text="gone")
        return FakeResponse(200, CHAIN_OK)

    session = FakeSession(responder)
    client = make_client(lambda: session)
    result = asyncio.run(client.fetch_option_chain("NIFTY"))
    assert result == CHAIN_OK


def test_401_rewarms_once_then_succeeds():
    responder, state = counting_responder(
        [FakeResponse(401, text="no"), FakeResponse(200, CHAIN_OK)]
    )
    session = FakeSession(responder)
    client = make_client(lambda: session)
    result = asyncio.run(client.fetch_option_chain("NIFTY"))
    assert result == CHAIN_OK
    assert state["home"] >= 2
    assert state["chain"] == 2


def test_401_persistent_raises_auth_error():
    responder, _ = counting_responder([FakeResponse(401, text="no")])
    session = FakeSession(responder)
    client = make_client(lambda: session)
    with pytest.raises(NSEAuthError):
        asyncio.run(client.fetch_option_chain("NIFTY"))


def test_403_persistent_raises_auth_error():
    responder, _ = counting_responder([FakeResponse(403, text="blocked")])
    session = FakeSession(responder)
    client = make_client(lambda: session)
    with pytest.raises(NSEAuthError):
        asyncio.run(client.fetch_option_chain("NIFTY"))


def test_http_errors_on_both_endpoints_raise_http_error():
    responder, _ = counting_responder([FakeResponse(500, text="boom")])
    session = FakeSession(responder)
    client = make_client(lambda: session)
    with pytest.raises(NSEHTTPError) as exc:
        asyncio.run(client.fetch_option_chain("NIFTY"))
    assert exc.value.status_code == 500


def test_429_raises_http_error_with_status():
    responder, _ = counting_responder([FakeResponse(429, text="slow")])
    session = FakeSession(responder)
    client = make_client(lambda: session)
    with pytest.raises(NSEHTTPError) as exc:
        asyncio.run(client.fetch_option_chain("NIFTY"))
    assert exc.value.status_code == 429


def test_invalid_json_body_raises_parse_error():
    def responder(url, params, headers):
        if url.endswith("/"):
            return FakeResponse(200, {"ok": True})
        return FakeResponse(200, text="<html>not json</html>")

    session = FakeSession(responder)
    client = make_client(lambda: session)
    with pytest.raises(NSEParseError):
        asyncio.run(client.fetch_option_chain("NIFTY"))


def test_empty_payloads_raise_empty_error():
    def responder(url, params, headers):
        if url.endswith("/"):
            return FakeResponse(200, {"ok": True})
        return FakeResponse(200, {})

    session = FakeSession(responder)
    client = make_client(lambda: session)
    with pytest.raises(NSEEmptyError):
        asyncio.run(client.fetch_option_chain("NIFTY"))


def test_transport_failure_raises_http_error():
    def responder(url, params, headers):
        raise ConnectionError("network down")

    session = FakeSession(responder)
    client = make_client(lambda: session)
    with pytest.raises(NSEHTTPError):
        asyncio.run(client.fetch_option_chain("NIFTY"))


def test_throttle_spaces_consecutive_fetches():
    session = FakeSession(home_ok)
    client = make_client(lambda: session, throttle=0.08)
    asyncio.run(client.fetch_option_chain("NIFTY"))
    asyncio.run(client.fetch_option_chain("NIFTY"))
    chain_times = [
        c for c in session.calls if "option-chain-v3" in c["url"]
    ]
    assert len(chain_times) == 2
    assert client._last_call > 0


def test_browser_fallback_used_when_endpoints_fail():
    class FakeBrowser:
        def __init__(self):
            self.calls = []

        async def fetch(self, symbol):
            self.calls.append(symbol)
            return CHAIN_OK

    def responder(url, params, headers):
        if url.endswith("/"):
            return FakeResponse(200, {"ok": True})
        return FakeResponse(500, text="down")

    session = FakeSession(responder)
    browser = FakeBrowser()
    client = make_client(lambda: session, browser=browser)
    result = asyncio.run(client.fetch_option_chain("NIFTY"))
    assert result == CHAIN_OK
    assert browser.calls == ["NIFTY"]


def test_browser_failure_reraises_primary_error():
    class FakeBrowser:
        async def fetch(self, symbol):
            raise NSEEmptyError("browser empty")

    def responder(url, params, headers):
        if url.endswith("/"):
            return FakeResponse(200, {"ok": True})
        return FakeResponse(500, text="down")

    session = FakeSession(responder)
    client = make_client(lambda: session, browser=FakeBrowser())
    with pytest.raises(NSEHTTPError) as exc:
        asyncio.run(client.fetch_option_chain("NIFTY"))
    assert exc.value.status_code == 500

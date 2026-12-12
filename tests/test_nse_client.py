import asyncio
import json
import time

import httpx
import pytest

from communication.nse_client import (
    NSEAuthError,
    NSEClient,
    NSEHTTPError,
    NSEParseError,
)

HOME = "https://www.nseindia.com"
API = f"{HOME}/api/option-chain-indices?symbol=NIFTY"
CHAIN_OK = {"records": {"data": [], "underlyingValue": 24850.25}}


def make_client(handler, throttle=0.0, timeout=5.0):
    transport = httpx.MockTransport(handler)
    return NSEClient(
        base_url=HOME,
        throttle_seconds=throttle,
        timeout=timeout,
        transport=transport,
    )


def test_warm_session_sends_browser_headers():
    seen = {}

    def handler(request):
        seen[request.url.path] = dict(request.headers)
        return httpx.Response(200, json={"ok": True})

    client = make_client(handler)
    asyncio.run(client.warm_session())
    headers = seen.get("/")
    assert headers is not None
    assert "user-agent" in headers
    assert headers["user-agent"].startswith("Mozilla/5.0")


def test_fetch_reuses_cookies_and_referer():
    seen = {}

    def handler(request):
        seen[request.url.path] = dict(request.headers)
        if request.url.path == "/":
            return httpx.Response(
                200, json={"ok": True}, headers={"Set-Cookie": "nsit=abc; Path=/"}
            )
        return httpx.Response(200, json=CHAIN_OK)

    client = make_client(handler)
    result = asyncio.run(client.fetch_option_chain("NIFTY"))
    assert result == CHAIN_OK
    api_headers = seen.get("/api/option-chain-indices")
    assert api_headers is not None
    assert "nsit=abc" in api_headers.get("cookie", "")
    assert api_headers.get("referer") == f"{HOME}/option-chain"


def test_fetch_returns_json_without_explicit_warm():
    def handler(request):
        if request.url.path == "/":
            return httpx.Response(
                200, json={"ok": True}, headers={"Set-Cookie": "nsit=abc; Path=/"}
            )
        return httpx.Response(200, json=CHAIN_OK)

    client = make_client(handler)
    result = asyncio.run(client.fetch_option_chain("NIFTY"))
    assert result == CHAIN_OK


def test_401_rewarms_once_then_succeeds():
    calls = {"home": 0, "api": 0}

    def handler(request):
        if request.url.path == "/":
            calls["home"] += 1
            return httpx.Response(
                200, json={"ok": True}, headers={"Set-Cookie": f"nsit=c{calls['home']}; Path=/"}
            )
        calls["api"] += 1
        if calls["api"] == 1:
            return httpx.Response(401, text="unauthorized")
        return httpx.Response(200, json=CHAIN_OK)

    client = make_client(handler)
    result = asyncio.run(client.fetch_option_chain("NIFTY"))
    assert result == CHAIN_OK
    assert calls["home"] >= 2
    assert calls["api"] == 2


def test_401_persistent_raises_auth_error():
    def handler(request):
        if request.url.path == "/":
            return httpx.Response(
                200, json={"ok": True}, headers={"Set-Cookie": "nsit=abc; Path=/"}
            )
        return httpx.Response(401, text="unauthorized")

    client = make_client(handler)
    with pytest.raises(NSEAuthError):
        asyncio.run(client.fetch_option_chain("NIFTY"))


def test_403_persistent_raises_auth_error():
    def handler(request):
        if request.url.path == "/":
            return httpx.Response(
                200, json={"ok": True}, headers={"Set-Cookie": "nsit=abc; Path=/"}
            )
        return httpx.Response(403, text="forbidden")

    client = make_client(handler)
    with pytest.raises(NSEAuthError):
        asyncio.run(client.fetch_option_chain("NIFTY"))


def test_non_auth_http_error_raises_http_error():
    def handler(request):
        if request.url.path == "/":
            return httpx.Response(200, json={"ok": True})
        return httpx.Response(500, text="boom")

    client = make_client(handler)
    with pytest.raises(NSEHTTPError) as exc:
        asyncio.run(client.fetch_option_chain("NIFTY"))
    assert exc.value.status == 500


def test_429_raises_http_error_with_status():
    def handler(request):
        if request.url.path == "/":
            return httpx.Response(200, json={"ok": True})
        return httpx.Response(429, text="slow down")

    client = make_client(handler)
    with pytest.raises(NSEHTTPError) as exc:
        asyncio.run(client.fetch_option_chain("NIFTY"))
    assert exc.value.status == 429


def test_invalid_json_body_raises_parse_error():
    def handler(request):
        if request.url.path == "/":
            return httpx.Response(
                200, json={"ok": True}, headers={"Set-Cookie": "nsit=abc; Path=/"}
            )
        return httpx.Response(200, text="<html>not json</html>")

    client = make_client(handler)
    with pytest.raises(NSEParseError):
        asyncio.run(client.fetch_option_chain("NIFTY"))


def test_timeout_raises_http_error():
    def handler(request):
        if request.url.path == "/":
            return httpx.Response(200, json={"ok": True})
        raise httpx.ConnectTimeout("slow")

    client = make_client(handler)
    with pytest.raises(NSEHTTPError):
        asyncio.run(client.fetch_option_chain("NIFTY"))


def test_throttle_spaces_consecutive_fetches():
    stamps = []

    def handler(request):
        if request.url.path == "/":
            return httpx.Response(
                200, json={"ok": True}, headers={"Set-Cookie": "nsit=abc; Path=/"}
            )
        stamps.append(time.monotonic())
        return httpx.Response(200, json=CHAIN_OK)

    client = make_client(handler, throttle=0.08)
    asyncio.run(client.fetch_option_chain("NIFTY"))
    asyncio.run(client.fetch_option_chain("NIFTY"))
    assert len(stamps) == 2
    assert stamps[1] - stamps[0] >= 0.075


def test_symbol_is_url_encoded_into_query():
    seen = {}

    def handler(request):
        seen["query"] = dict(request.url.params)
        if request.url.path == "/":
            return httpx.Response(
                200, json={"ok": True}, headers={"Set-Cookie": "nsit=abc; Path=/"}
            )
        return httpx.Response(200, json=CHAIN_OK)

    client = make_client(handler)
    asyncio.run(client.fetch_option_chain("NIFTY"))
    assert seen["query"]["symbol"] == "NIFTY"

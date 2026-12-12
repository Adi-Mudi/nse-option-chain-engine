import asyncio
import time

from curl_cffi import requests as creq

BASE_URL = "https://www.nseindia.in"
CONTRACT_INFO_PATH = "/api/option-chain-contract-info"
CHAIN_ENDPOINTS = (
    ("/api/option-chain-v3", {"type": "Indices"}),
    ("/api/option-chain-indices", {}),
)
USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)


class NSEError(Exception):
    pass


class NSEAuthError(NSEError):
    pass


class NSEHTTPError(NSEError):
    def __init__(self, message, status=None):
        super().__init__(message)
        self.status_code = status


class NSEParseError(NSEError):
    pass


class NSEEmptyError(NSEError):
    pass


class NSEClient:
    def __init__(
        self,
        base_url=BASE_URL,
        throttle_seconds=3.0,
        timeout=10.0,
        session_factory=None,
        browser=None,
    ):
        self.base_url = base_url.rstrip("/")
        self.throttle_seconds = throttle_seconds
        self.timeout = timeout
        self._session_factory = session_factory
        self._browser = browser
        self._session = None
        self._warmed = False
        self._last_call = 0.0
        self._lock = None
        self._lock_loop = None

    def _headers(self, accept):
        return {
            "User-Agent": USER_AGENT,
            "Accept": accept,
            "Accept-Language": "en-US,en;q=0.9",
            "Accept-Encoding": "gzip, deflate",
            "sec-ch-ua": '"Chromium";v="131", "Not_A Brand";v="24"',
            "sec-ch-ua-mobile": "?0",
            "sec-ch-ua-platform": '"Linux"',
            "Sec-Fetch-Site": "same-origin",
            "Sec-Fetch-Mode": "cors",
            "Sec-Fetch-Dest": "empty",
            "Referer": f"{self.base_url}/option-chain",
        }

    def _get_session(self):
        if self._session is None:
            if self._session_factory is not None:
                self._session = self._session_factory()
            else:
                self._session = creq.Session(impersonate="chrome", timeout=self.timeout)
        return self._session

    def _get_lock(self):
        loop = asyncio.get_running_loop()
        if self._lock is None or self._lock_loop is not loop:
            self._lock = asyncio.Lock()
            self._lock_loop = loop
        return self._lock

    async def _throttle(self):
        async with self._get_lock():
            now = time.monotonic()
            wait = self._last_call + self.throttle_seconds - now
            if wait > 0:
                await asyncio.sleep(wait)
            self._last_call = time.monotonic()

    def _warm_sync(self):
        session = self._get_session()
        headers = self._headers(
            "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8"
        )
        headers["Sec-Fetch-Mode"] = "navigate"
        headers["Sec-Fetch-Dest"] = "document"
        headers["Upgrade-Insecure-Requests"] = "1"
        try:
            resp = session.get(f"{self.base_url}/", headers=headers)
        except Exception as exc:
            raise NSEHTTPError(f"homepage unreachable: {exc}") from exc
        if resp.status_code != 200:
            raise NSEHTTPError(
                f"homepage status {resp.status_code}", status=resp.status_code
            )
        self._warmed = True

    async def warm_session(self):
        await asyncio.to_thread(self._warm_sync)

    def _expiry_sync(self, symbol):
        session = self._get_session()
        try:
            resp = session.get(
                f"{self.base_url}{CONTRACT_INFO_PATH}",
                params={"symbol": symbol},
                headers=self._headers("application/json, text/plain, */*"),
            )
        except Exception as exc:
            raise NSEHTTPError(f"contract-info failed: {exc}") from exc
        if resp.status_code != 200:
            raise NSEHTTPError(
                f"contract-info status {resp.status_code}",
                status=resp.status_code,
            )
        try:
            payload = resp.json()
        except Exception as exc:
            raise NSEParseError("contract-info is not valid JSON") from exc
        dates = payload.get("expiryDates") or []
        if not dates:
            raise NSEEmptyError("contract-info returned no expiryDates")
        return dates[0]

    def _chain_sync(self, symbol):
        session = self._get_session()
        if not self._warmed:
            self._warm_sync()
        expiry = self._expiry_sync(symbol)
        last_error = None
        for path, extra in CHAIN_ENDPOINTS:
            params = {**extra, "symbol": symbol, "expiry": expiry}
            headers = self._headers("application/json, text/plain, */*")
            try:
                resp = session.get(
                    f"{self.base_url}{path}", params=params, headers=headers
                )
            except Exception as exc:
                last_error = NSEHTTPError(f"request failed: {exc}")
                continue
            if resp.status_code in (401, 403):
                self._warm_sync()
                try:
                    resp = session.get(
                        f"{self.base_url}{path}", params=params, headers=headers
                    )
                except Exception as exc:
                    last_error = NSEHTTPError(f"request failed: {exc}")
                    continue
                if resp.status_code in (401, 403):
                    raise NSEAuthError(
                        f"auth rejected with status {resp.status_code}"
                    )
            if resp.status_code != 200:
                last_error = NSEHTTPError(
                    f"api status {resp.status_code}", status=resp.status_code
                )
                continue
            try:
                payload = resp.json()
            except Exception as exc:
                raise NSEParseError("response body is not valid JSON") from exc
            if not payload or not payload.get("records", {}).get("data"):
                last_error = NSEEmptyError(f"{path} returned empty payload")
                continue
            return payload
        if last_error is not None:
            raise last_error
        raise NSEHTTPError("no chain endpoint succeeded")

    async def fetch_option_chain(self, symbol):
        await self._throttle()
        try:
            return await asyncio.to_thread(self._chain_sync, symbol)
        except (NSEAuthError, NSEHTTPError, NSEEmptyError, NSEParseError) as first:
            if self._browser is None:
                raise
            try:
                return await self._browser.fetch(symbol)
            except NSEError:
                raise first
            except Exception as exc:
                raise first from exc

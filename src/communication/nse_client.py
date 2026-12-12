import asyncio
import time

import httpx

BASE_URL = "https://www.nseindia.com"
OPTION_CHAIN_PATH = "/api/option-chain-indices"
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
        self.status = status


class NSEParseError(NSEError):
    pass


class NSEClient:
    def __init__(self, base_url=BASE_URL, throttle_seconds=3.0, timeout=10.0, transport=None):
        self.base_url = base_url.rstrip("/")
        self.throttle_seconds = throttle_seconds
        self.timeout = timeout
        self._transport = transport
        self._client = None
        self._loop = None
        self._cookie_dict = {}
        self._warmed = False
        self._last_call = 0.0
        self._lock = None
        self._lock_loop = None

    def _default_headers(self):
        return {
            "User-Agent": USER_AGENT,
            "Accept": "application/json, text/plain, */*",
            "Accept-Language": "en-US,en;q=0.9",
            "Referer": f"{self.base_url}/option-chain",
        }

    def _get_http(self):
        loop = asyncio.get_running_loop()
        if self._client is None or self._loop is not loop:
            if self._client is not None:
                self._cookie_dict = {
                    cookie.name: cookie.value for cookie in self._client.cookies.jar
                }
            self._client = httpx.AsyncClient(
                base_url=self.base_url,
                headers=self._default_headers(),
                cookies=self._cookie_dict,
                timeout=self.timeout,
                transport=self._transport,
                follow_redirects=True,
            )
            self._loop = loop
        return self._client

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

    async def warm_session(self):
        http = self._get_http()
        try:
            resp = await http.get("/")
        except httpx.HTTPError as exc:
            raise NSEHTTPError(f"homepage unreachable: {exc}") from exc
        if resp.status_code != 200:
            raise NSEHTTPError(
                f"homepage status {resp.status_code}", status=resp.status_code
            )
        self._warmed = True

    async def _get_chain(self, http, symbol):
        try:
            return await http.get(OPTION_CHAIN_PATH, params={"symbol": symbol})
        except httpx.HTTPError as exc:
            raise NSEHTTPError(f"request failed: {exc}") from exc

    async def fetch_option_chain(self, symbol):
        await self._throttle()
        http = self._get_http()
        if not self._warmed:
            await self.warm_session()
        resp = await self._get_chain(http, symbol)
        if resp.status_code in (401, 403):
            await self.warm_session()
            resp = await self._get_chain(http, symbol)
            if resp.status_code in (401, 403):
                raise NSEAuthError(f"auth rejected with status {resp.status_code}")
        if resp.status_code != 200:
            raise NSEHTTPError(
                f"api status {resp.status_code}", status=resp.status_code
            )
        try:
            return resp.json()
        except ValueError as exc:
            raise NSEParseError("response body is not valid JSON") from exc

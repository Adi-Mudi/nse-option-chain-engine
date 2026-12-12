import asyncio

from communication.nse_client import BASE_URL, NSEEmptyError, NSEError

CHAIN_JS = """
async () => {
  const info = await fetch("/api/option-chain-contract-info?symbol=NIFTY", {
    headers: { Accept: "application/json" },
  });
  const infoData = await info.json();
  const expiry = (infoData.expiryDates && infoData.expiryDates[0]) || "";
  const resp = await fetch(
    "/api/option-chain-v3?type=Indices&symbol=NIFTY&expiry=" +
      encodeURIComponent(expiry),
    { headers: { Accept: "application/json" } }
  );
  if (!resp.ok) return { __status: resp.status };
  return await resp.json();
}
"""


class BrowserFetcher:
    def __init__(self, base_url=BASE_URL, timeout_ms=25000):
        self.base_url = base_url.rstrip("/")
        self.timeout_ms = timeout_ms
        self._lock = asyncio.Lock()
        self._playwright = None
        self._browser = None
        self._page = None

    async def _ensure_page(self):
        if self._page is not None:
            return self._page
        from playwright.async_api import async_playwright

        self._playwright = await async_playwright().start()
        self._browser = await self._playwright.chromium.launch(
            channel="chromium",
            headless=True,
            args=[
                "--disable-http2",
                "--disable-quic",
                "--disable-blink-features=AutomationControlled",
            ],
        )
        context = await self._browser.new_context(
            user_agent=(
                "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
                "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
            ),
            locale="en-US",
        )
        page = await context.new_page()
        page.set_default_timeout(self.timeout_ms)
        await page.goto(
            f"{self.base_url}/option-chain", wait_until="domcontentloaded"
        )
        await page.wait_for_timeout(2500)
        self._page = page
        return page

    async def fetch(self, symbol):
        async with self._lock:
            page = await self._ensure_page()
            payload = await page.evaluate(CHAIN_JS)
            if isinstance(payload, dict) and payload.get("__status"):
                await page.goto(
                    f"{self.base_url}/option-chain", wait_until="domcontentloaded"
                )
                await page.wait_for_timeout(3000)
                payload = await page.evaluate(CHAIN_JS)
            if (
                not isinstance(payload, dict)
                or not payload.get("records", {}).get("data")
            ):
                raise NSEEmptyError("browser fetch returned empty payload")
            return payload

    async def close(self):
        async with self._lock:
            if self._browser is not None:
                await self._browser.close()
                self._browser = None
                self._page = None
            if self._playwright is not None:
                await self._playwright.stop()
                self._playwright = None

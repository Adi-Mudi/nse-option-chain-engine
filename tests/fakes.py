import json


class FakeResponse:
    def __init__(self, status=200, payload=None, text=None):
        self.status_code = status
        self._payload = payload
        if text is not None:
            self.text = text
        elif payload is not None:
            self.text = json.dumps(payload)
        else:
            self.text = ""

    def json(self):
        if self._payload is not None:
            return self._payload
        return json.loads(self.text)


class FakeSession:
    def __init__(self, responder):
        self.responder = responder
        self.calls = []

    def get(self, url, params=None, headers=None):
        record = {"url": url, "params": dict(params or {}), "headers": dict(headers or {})}
        self.calls.append(record)
        return self.responder(url, record["params"], record["headers"])


CHAIN_OK = {
    "records": {
        "underlyingValue": 24850.25,
        "expiryDates": ["18-Dec-2026"],
        "data": [
            {
                "strikePrice": 24800,
                "expiryDate": "18-Dec-2026",
                "CE": {
                    "lastPrice": 120.5,
                    "openInterest": 1542300,
                    "changeinOpenInterest": 23400,
                    "impliedVolatility": 12.4,
                    "totalTradedVolume": 452100,
                    "buyPrice1": 120.35,
                    "sellPrice1": 120.65,
                    "buyQuantity1": 75,
                    "sellQuantity1": 50,
                },
                "PE": {
                    "lastPrice": 95.2,
                    "openInterest": 1893100,
                    "changeinOpenInterest": -12300,
                    "impliedVolatility": 13.1,
                    "totalTradedVolume": 398400,
                    "buyPrice1": 95.0,
                    "sellPrice1": 95.4,
                    "buyQuantity1": 100,
                    "sellQuantity1": 125,
                },
            }
        ],
    }
}

CONTRACT_INFO = {"expiryDates": ["15-Dec-2026", "22-Dec-2026"]}


def home_ok(url, params, headers):
    if "contract-info" in url:
        return FakeResponse(200, CONTRACT_INFO)
    if url.endswith("/"):
        return FakeResponse(200, {"ok": True})
    return FakeResponse(200, CHAIN_OK)


def make_client(session_factory, browser=None, throttle=0.0):
    from communication.nse_client import NSEClient

    return NSEClient(
        throttle_seconds=throttle,
        timeout=5.0,
        session_factory=session_factory,
        browser=browser,
    )

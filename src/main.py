import asyncio
import os
import sys
from contextlib import asynccontextmanager, suppress
from datetime import datetime
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse

from communication.browser_fetch import BrowserFetcher
from communication.nse_client import NSEClient, NSEError
from repository.sqlite_repository import SqliteRepository
from scheduler import POLL_INTERVAL_SECONDS, market_hours_gate
from service.chain_service import DEFAULT_SYMBOL, ChainService

DB_PATH = os.environ.get("NSE_DB_PATH", "data/live.db")
WEB_DIR = Path(__file__).resolve().parent / "web"
STARTUP_FETCH = os.environ.get("NSE_STARTUP_FETCH", "1") == "1"


async def poll_loop(service, engine):
    while True:
        now = datetime.now()
        if engine["running"] and market_hours_gate(now):
            try:
                snapshot = await service.poll_once(now)
                engine["last_fetch_at"] = snapshot.fetched_at.isoformat()
            except NSEError as exc:
                print(f"poll failed: {exc}", file=sys.stderr, flush=True)
            except Exception as exc:
                print(f"poll crashed: {exc!r}", file=sys.stderr, flush=True)
        await asyncio.sleep(POLL_INTERVAL_SECONDS)


async def startup_fetch(service):
    try:
        await asyncio.wait_for(service.poll_once(datetime.now()), timeout=90)
        print("startup fetch: snapshot stored", file=sys.stderr, flush=True)
        return True
    except Exception as exc:
        print(f"startup fetch skipped: {exc!r}", file=sys.stderr, flush=True)
        return False


@asynccontextmanager
async def lifespan(app: FastAPI):
    task = None
    browser = None
    if getattr(app.state, "repository", None) is None:
        Path(DB_PATH).parent.mkdir(parents=True, exist_ok=True)
        repository = SqliteRepository(DB_PATH)
        browser = BrowserFetcher()
        client = NSEClient(
            throttle_seconds=float(os.environ.get("NSE_THROTTLE_SECONDS", "3.0")),
            browser=browser,
        )
        service = ChainService(client=client, repository=repository)
        engine = {"running": True, "last_fetch_at": None}
        app.state.repository = repository
        app.state.service = service
        app.state.browser = browser
        app.state.engine = engine
        if STARTUP_FETCH:
            if await startup_fetch(service):
                engine["last_fetch_at"] = datetime.now().isoformat()
        task = asyncio.create_task(poll_loop(service, engine))
    yield
    if task is not None:
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task
    if browser is not None:
        with suppress(Exception):
            await browser.close()


app = FastAPI(title="nse-option-chain-engine", lifespan=lifespan)
app.state.repository = None
app.state.service = None
app.state.browser = None
app.state.engine = {"running": True, "last_fetch_at": None}


@app.get("/chain/{symbol}")
def latest_chain(symbol: str):
    if symbol != DEFAULT_SYMBOL:
        raise HTTPException(status_code=404, detail="unknown symbol")
    repository = app.state.repository
    if repository is None:
        raise HTTPException(status_code=503, detail="no snapshot yet")
    snapshot = repository.get_latest(symbol)
    if snapshot is None:
        raise HTTPException(status_code=503, detail="no snapshot yet")
    return snapshot


def _engine_state():
    engine = getattr(app.state, "engine", None)
    if engine is None:
        return {"status": "stopped", "market_open": market_hours_gate(datetime.now()), "last_fetch_at": None}
    return {
        "status": "running" if engine["running"] else "stopped",
        "market_open": market_hours_gate(datetime.now()),
        "last_fetch_at": engine.get("last_fetch_at"),
    }


@app.post("/engine/start")
def engine_start():
    engine = getattr(app.state, "engine", None)
    if engine is not None:
        engine["running"] = True
    return _engine_state()


@app.post("/engine/stop")
def engine_stop():
    engine = getattr(app.state, "engine", None)
    if engine is not None:
        engine["running"] = False
    return _engine_state()


@app.get("/engine/status")
def engine_status():
    return _engine_state()


@app.get("/")
def dashboard():
    return FileResponse(WEB_DIR / "index.html")

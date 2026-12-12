from fastapi import FastAPI, HTTPException

from service.chain_service import DEFAULT_SYMBOL

app = FastAPI(title="nse-option-chain-engine")
app.state.repository = None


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

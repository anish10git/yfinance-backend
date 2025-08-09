from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
import yfinance as yf

app = FastAPI()
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],   # later restrict to your Lovable domain
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

def normalize_symbol(symbol: str, exchange: str) -> str:
    s = symbol.strip().upper()
    if exchange == "NSE" and not s.endswith(".NS"):
        s = s + ".NS"
    if exchange == "BSE" and not s.endswith(".BO"):
        s = s + ".BO"
    return s

def pct(curr, prev):
    if curr is None or prev is None or prev == 0:
        return None
    return round(((curr - prev) / prev) * 100, 2)

class StockSnapshot(BaseModel):
    name: str | None
    price: float | None
    prev_close: float | None
    open: float | None
    day_high: float | None
    day_low: float | None
    volume: int | None
    percent_change: float | None
    currency: str | None

class StockHistory(BaseModel):
    labels: list[str]
    open: list[float] | None
    high: list[float] | None
    low: list[float] | None
    close: list[float]
    volume: list[int] | None

class StockResponse(BaseModel):
    snapshot: StockSnapshot
    history: StockHistory

@app.get("/stock/{symbol}", response_model=StockResponse)
def get_stock(
    symbol: str,
    exchange: str = Query("NSE", pattern="^(NSE|BSE)$"),
    period: str = Query("1mo"),      # 1d,5d,1mo,3mo,6mo,1y,2y,5y,max
    interval: str = Query("1d"),     # 1m,2m,5m,15m,30m,60m,1d,1wk,1mo
):
    sym = normalize_symbol(symbol, exchange)
    t = yf.Ticker(sym)

    # History for charts
    try:
        hist = t.history(period=period, interval=interval, auto_adjust=False)
        if hist is None or hist.empty:
            raise ValueError("No historical data")
        labels = [idx.strftime("%Y-%m-%d %H:%M") for idx in hist.index]
        open_  = hist["Open"].round(2).tolist()  if "Open"   in hist else None
        high_  = hist["High"].round(2).tolist()  if "High"   in hist else None
        low_   = hist["Low"].round(2).tolist()   if "Low"    in hist else None
        close_ = hist["Close"].round(2).tolist()
        vol_   = hist["Volume"].astype("Int64").tolist() if "Volume" in hist else None
    except Exception as e:
        raise HTTPException(status_code=404, detail=f"History error: {e}")

    # Snapshot (current-ish)
    price = prev_close = open_px = day_high = day_low = None
    volume_now = None
    currency = None
    name = None

    # fast_info (quicker) + fallback to info
    try:
        fi = t.fast_info
        price      = float(fi.get("last_price"))      if fi.get("last_price")      is not None else None
        prev_close = float(fi.get("previous_close"))  if fi.get("previous_close")  is not None else None
        open_px    = float(fi.get("open"))            if fi.get("open")            is not None else None
        day_high   = float(fi.get("day_high"))        if fi.get("day_high")        is not None else None
        day_low    = float(fi.get("day_low"))         if fi.get("day_low")         is not None else None
        volume_now = int(fi.get("last_volume"))       if fi.get("last_volume")     is not None else None
        currency   = fi.get("currency")
    except Exception:
        pass

    if price is None and close_:
        price = close_[-1]

    try:
        info = t.info
        name = info.get("longName") or info.get("shortName")
        currency   = currency   or info.get("currency")
        volume_now = volume_now or info.get("volume")
        open_px    = open_px    or info.get("open")
        day_high   = day_high   or info.get("dayHigh")
        day_low    = day_low    or info.get("dayLow")
        prev_close = prev_close or info.get("previousClose")
    except Exception:
        pass

    return {
        "snapshot": {
            "name": name,
            "price": price,
            "prev_close": prev_close,
            "open": open_px,
            "day_high": day_high,
            "day_low": day_low,
            "volume": volume_now,
            "percent_change": pct(price, prev_close),
            "currency": currency,
        },
        "history": {
            "labels": labels,
            "open": open_,
            "high": high_,
            "low": low_,
            "close": close_,
            "volume": vol_,
        },
    }

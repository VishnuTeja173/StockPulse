"""One gateway to market data (Yahoo Finance via yfinance).

Every function here is synchronous and blocking; async routes must call them through
`run_sync` (or Starlette's threadpool). Results are cached in bounded TTL caches.
Yahoo data is unofficial and may be delayed.
"""
import logging
from concurrent.futures import ThreadPoolExecutor
from typing import Dict, Iterable, List, Optional

import pandas as pd
import yfinance as yf
from starlette.concurrency import run_in_threadpool

from app.core.cache import chart_cache, quote_cache, research_cache
from app.core.timeutil import IST
from app.market.calendar import DEFAULT_CLOSE, DEFAULT_OPEN
from app.market.indicators import ema, sma
from app.market.universe import bare_symbol

log = logging.getLogger("stockpulse.market")
DATA_SOURCE = "Yahoo Finance via yfinance (unofficial; may be delayed)"
PERIOD_MAP = {"1W": "5d", "1M": "1mo", "3M": "3mo", "6M": "6mo", "1Y": "1y", "2Y": "2y"}
_fanout_pool = ThreadPoolExecutor(max_workers=8, thread_name_prefix="quotes")


async def run_sync(func, *args, **kwargs):
    """Run a blocking call off the event loop."""
    return await run_in_threadpool(func, *args, **kwargs)


def _empty_quote(symbol: str) -> dict:
    return {"symbol": symbol, "ticker_used": symbol, "current_price": 0, "prev_close": 0, "change": 0,
            "change_percent": 0, "company_name": symbol, "volume": 0, "week52_high": 0, "week52_low": 0,
            "error": "No quote available"}


def _fetch_quote(symbol: str) -> dict:
    clean = bare_symbol(symbol)
    for suffix in (".NS", ".BO"):
        ticker_symbol = clean + suffix
        try:
            ticker = yf.Ticker(ticker_symbol)
            hist = ticker.history(period="5d")
            if hist is None or hist.empty:
                continue
            price = float(hist["Close"].iloc[-1])
            prev = float(hist["Close"].iloc[-2]) if len(hist) > 1 else price
            info = ticker.fast_info
            try:
                high52 = getattr(info, "year_high", None) or 0
                low52 = getattr(info, "year_low", None) or 0
            except Exception:
                high52, low52 = 0, 0
            return {
                "symbol": clean, "ticker_used": ticker_symbol,
                "current_price": round(price, 2), "prev_close": round(prev, 2),
                "change": round(price - prev, 2),
                "change_percent": round((price - prev) / prev * 100, 2) if prev else 0,
                "company_name": clean,
                "volume": int(hist["Volume"].iloc[-1] or 0) if "Volume" in hist else 0,
                "week52_high": round(float(high52), 2), "week52_low": round(float(low52), 2),
                "as_of": hist.index[-1].isoformat(),
            }
        except Exception as exc:  # try the next exchange suffix
            log.debug("quote %s failed: %s", ticker_symbol, exc)
    return _empty_quote(clean)


def quote(symbol: str) -> dict:
    """Latest quote (cached ~60 s). Never raises; check `current_price > 0`."""
    clean = bare_symbol(symbol)
    cached = quote_cache.get(clean)
    if cached is not None:
        return cached
    result = _fetch_quote(clean)
    if result.get("current_price"):
        quote_cache.set(clean, result)
    return result


def quotes(symbols: Iterable[str]) -> Dict[str, dict]:
    """Quotes for many symbols, fetched concurrently (at most 8 at a time)."""
    unique = list(dict.fromkeys(bare_symbol(s) for s in symbols if s and s.strip()))
    return dict(zip(unique, _fanout_pool.map(quote, unique)))


def daily_history(symbol: str, period: str = "6mo") -> pd.DataFrame:
    """Daily OHLCV (index tz-naive dates). Raises ValueError when nothing is available."""
    clean = bare_symbol(symbol)
    key = ("daily", clean, period)

    def load():
        for suffix in (".NS", ".BO"):
            try:
                frame = yf.Ticker(clean + suffix).history(period=period, interval="1d", auto_adjust=True)
            except Exception:
                frame = None
            if frame is None or frame.empty or len(frame) < 2:
                try:
                    frame = yf.download(clean + suffix, period=period, interval="1d", progress=False,
                                        auto_adjust=True, multi_level_index=False)
                except Exception:
                    frame = None
            if frame is not None and not frame.empty and len(frame) >= 2:
                frame = frame.dropna(subset=["Open", "High", "Low", "Close"]).sort_index()
                frame.index = frame.index.tz_localize(None) if frame.index.tz is not None else frame.index
                frame.attrs["ticker"] = clean + suffix
                return frame
        raise ValueError(f"No daily data available for {clean}")

    return research_cache.get_or_set(key, load)


def to_ist_session(frame: pd.DataFrame) -> pd.DataFrame:
    """Localise an intraday frame to IST and keep regular-session bars only."""
    frame = frame.dropna(subset=["Open", "High", "Low", "Close"]).copy()
    if frame.empty:
        return frame
    frame.index = frame.index.tz_localize(IST) if frame.index.tz is None else frame.index.tz_convert(IST)
    frame = frame.sort_index()
    return frame[(frame.index.time >= DEFAULT_OPEN) & (frame.index.time < DEFAULT_CLOSE)]


def intraday(symbol: str, period: str = "5d", interval: str = "5m", cache_seconds: bool = True) -> pd.DataFrame:
    """Intraday NSE bars in IST, regular session only. Raises ValueError when empty."""
    clean = bare_symbol(symbol)

    def load():
        frame = yf.Ticker(f"{clean}.NS").history(period=period, interval=interval, auto_adjust=True, prepost=False)
        if frame is None or frame.empty:
            raise ValueError(f"No {interval} NSE data available for {clean}")
        frame = to_ist_session(frame)
        if frame.empty:
            raise ValueError(f"No regular-session bars available for {clean}")
        return frame

    if not cache_seconds:
        return load()
    # Intraday bars change every minute; keep them only briefly.
    key = ("intraday", clean, period, interval)
    cached = quote_cache.get(key)
    if cached is not None:
        return cached
    frame = load()
    quote_cache.set(key, frame)
    return frame


def index_intraday(ticker: str = "^NSEI", period: str = "5d", interval: str = "5m") -> pd.DataFrame:
    """Intraday bars for an index (Yahoo ticker such as ^NSEI), IST, regular session. Cached briefly."""
    key = ("index_intraday", ticker, period, interval)
    cached = quote_cache.get(key)
    if cached is not None:
        return cached
    frame = yf.Ticker(ticker).history(period=period, interval=interval, auto_adjust=False, prepost=False)
    if frame is None or frame.empty:
        raise ValueError(f"No {interval} data available for {ticker}")
    frame = to_ist_session(frame)
    if frame.empty:
        raise ValueError(f"No regular-session bars available for {ticker}")
    quote_cache.set(key, frame)
    return frame


def batch_intraday(symbols: List[str], period: str = "5d", interval: str = "5m") -> Dict[str, pd.DataFrame]:
    """One batched download for many symbols; missing symbols are simply absent."""
    tickers = [f"{bare_symbol(s)}.NS" for s in symbols]
    if not tickers:
        return {}
    data = yf.download(tickers=tickers, period=period, interval=interval, auto_adjust=True, group_by="ticker",
                       threads=True, progress=False, prepost=False, timeout=20, multi_level_index=True)
    out: Dict[str, pd.DataFrame] = {}
    if data is None or data.empty:
        return out
    for symbol, ticker in zip(symbols, tickers):
        try:
            if isinstance(data.columns, pd.MultiIndex):
                if ticker not in data.columns.get_level_values(0):
                    continue
                bars = data[ticker]
            else:
                bars = data
            bars = to_ist_session(bars)
            if not bars.empty:
                out[bare_symbol(symbol)] = bars
        except Exception:
            continue
    return out


def batch_daily_closes(symbols: List[str], period: str = "1y") -> pd.DataFrame:
    """Daily close (and volume) panel for many symbols in one request."""
    tickers = [f"{bare_symbol(s)}.NS" for s in symbols]
    return yf.download(tickers, period=period, interval="1d", progress=False, auto_adjust=True, threads=True)


def chart(symbol: str, period: str = "3M") -> dict:
    """OHLCV candles plus MA20/50/200 and EMA9/21 in lightweight-charts format (cached 5 min)."""
    clean = bare_symbol(symbol)
    yf_period = PERIOD_MAP.get(period.upper(), "3mo")
    key = (clean, yf_period)
    cached = chart_cache.get(key)
    if cached is not None:
        return cached
    # Load extra history so long moving averages are defined from the first visible bar.
    try:
        full = daily_history(clean, "2y")
    except ValueError:
        return {"symbol": clean, "period": period, "candles": [], "ma20": [], "ma50": [], "ma200": [],
                "ema9": [], "ema21": []}
    visible_from = full.index[-1] - pd.tseries.frequencies.to_offset(
        {"5d": "7D", "1mo": "31D", "3mo": "92D", "6mo": "183D", "1y": "366D", "2y": "732D"}[yf_period])
    close = full["Close"]
    lines = {"ma20": sma(close, 20), "ma50": sma(close, 50), "ma200": sma(close, 200),
             "ema9": ema(close, 9), "ema21": ema(close, 21)}
    view = full[full.index >= visible_from]
    candles = [{"time": str(idx.date()), "open": round(float(r.Open), 2), "high": round(float(r.High), 2),
                "low": round(float(r.Low), 2), "close": round(float(r.Close), 2),
                "volume": int(r.Volume or 0) if "Volume" in view else 0}
               for idx, r in view.iterrows()]
    result = {"symbol": clean, "period": period, "candles": candles}
    for name, series in lines.items():
        series = series[series.index >= visible_from]
        result[name] = [{"time": str(idx.date()), "value": round(float(v), 2)}
                        for idx, v in series.items() if pd.notna(v)]
    chart_cache.set(key, result)
    return result


async def quotes_async(symbols: Iterable[str]) -> Dict[str, dict]:
    return await run_sync(quotes, list(symbols))


def index_quote(yahoo_ticker: str) -> Optional[dict]:
    """Quote for an index ticker such as ^NSEI (cached)."""
    key = ("index", yahoo_ticker)
    cached = quote_cache.get(key)
    if cached is not None:
        return cached
    try:
        hist = yf.Ticker(yahoo_ticker).history(period="5d")
        if hist is None or hist.empty:
            return None
        price = float(hist["Close"].iloc[-1])
        prev = float(hist["Close"].iloc[-2]) if len(hist) > 1 else price
        result = {"ticker": yahoo_ticker, "price": round(price, 2),
                  "change_percent": round((price - prev) / prev * 100, 2) if prev else 0}
        quote_cache.set(key, result)
        return result
    except Exception:
        return None


__all__ = ["DATA_SOURCE", "run_sync", "quote", "quotes", "quotes_async", "daily_history", "intraday",
           "batch_intraday", "batch_daily_closes", "chart", "index_quote", "to_ist_session"]

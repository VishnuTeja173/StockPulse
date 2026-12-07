"""NSE-focused intraday data and deterministic opening-range workflow.

Quotes are sourced from Yahoo Finance through yfinance and are unofficial,
delayed and unsuitable as broker execution prices. This module never submits orders.
"""
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, time, timedelta
from pathlib import Path
import threading
import time as time_module
from typing import Any, Dict, Iterable, List, Optional
from zoneinfo import ZoneInfo

import pandas as pd
import yfinance as yf

INDIA_TZ = ZoneInfo("Asia/Kolkata")
DATA_SOURCE = "Yahoo Finance via yfinance (unofficial; may be delayed)"
BAR_MINUTES = 5
OPEN_TIME = time(9, 15)
CLOSE_TIME = time(15, 30)


def nse_universe(limit: int = 200) -> List[str]:
    path = Path(__file__).resolve().parents[1] / "nifty200.txt"
    raw = path.read_text(encoding="utf-8").replace("\n", ",").split(",")
    symbols = []
    for item in raw:
        symbol = item.strip().upper()
        if symbol and not symbol.startswith("DUMMY") and symbol not in symbols:
            symbols.append(symbol)
    return symbols[:max(1, min(int(limit), 200))]


def normalize_symbol(value: str) -> str:
    symbol = value.strip().upper().replace(".NS", "")
    if not symbol or len(symbol) > 24 or not all(ch.isalnum() or ch in "&-." for ch in symbol):
        raise ValueError("Enter a valid NSE symbol (without the .NS suffix)")
    return symbol


def _intraday(symbol: str, period: str = "5d", interval: str = "5m") -> pd.DataFrame:
    clean = normalize_symbol(symbol)
    frame = yf.Ticker(f"{clean}.NS").history(period=period, interval=interval, auto_adjust=True, prepost=False)
    if frame is None or frame.empty:
        raise ValueError(f"No 5-minute NSE data available for {clean}")
    frame = frame.dropna(subset=["Open", "High", "Low", "Close"])
    if frame.index.tz is None:
        frame.index = frame.index.tz_localize(INDIA_TZ)
    else:
        frame.index = frame.index.tz_convert(INDIA_TZ)
    frame = frame.sort_index()
    frame = frame[(frame.index.time >= OPEN_TIME) & (frame.index.time < CLOSE_TIME)]
    if frame.empty:
        raise ValueError(f"No regular-session bars available for {clean}")
    return frame


def _session_bars(frame: pd.DataFrame, now: datetime, bar_minutes: int = BAR_MINUTES) -> tuple:
    local_now = now.astimezone(INDIA_TZ) if now.tzinfo else now.replace(tzinfo=INDIA_TZ)
    session_date = frame.index[-1].date()
    bars = frame[frame.index.date == session_date].copy()
    if session_date == local_now.date():
        bars = bars[bars.index + pd.Timedelta(minutes=bar_minutes) <= local_now]
    return session_date, bars, session_date == local_now.date()


def opening_range_setup(symbol: str, now: Optional[datetime] = None, range_minutes: int = 15,
                        interval: str = "5m", stop_rule: str = "or_low", target_r: float = 2.0,
                        stop_pct: float = 1.0) -> Dict[str, Any]:
    clean = normalize_symbol(symbol)
    if interval not in ("1m", "5m"):
        raise ValueError("Intraday interval must be 1m or 5m")
    bar_minutes = int(interval[:-1])
    if range_minutes not in (5, 10, 15, 20, 30, 45, 60) or range_minutes % bar_minutes:
        raise ValueError("Opening range must be 5, 10, 15, 20, 30, 45 or 60 minutes and align to selected candles")
    if stop_rule not in ("or_low", "or_mid", "percent"):
        raise ValueError("Stop rule must be or_low, or_mid or percent")
    if not 1 <= float(target_r) <= 5 or not 0.1 <= float(stop_pct) <= 20:
        raise ValueError("Target R must be 1–5 and percent stop must be 0.1–20%")
    current_time = now or datetime.now(INDIA_TZ)
    frame = _intraday(clean, period="5d", interval=interval)
    session_date, bars, is_today = _session_bars(frame, current_time, bar_minutes)
    local_now = current_time.astimezone(INDIA_TZ) if current_time.tzinfo else current_time.replace(tzinfo=INDIA_TZ)
    range_end = (datetime.combine(datetime.today(), OPEN_TIME) + timedelta(minutes=range_minutes)).time()
    opening = bars[(bars.index.time >= OPEN_TIME) & (bars.index.time < range_end)]
    result: Dict[str, Any] = {
        "symbol": clean, "exchange": "NSE", "currency": "INR", "session_date": session_date.isoformat(),
        "as_of": bars.index[-1].isoformat() if not bars.empty else None, "source": DATA_SOURCE,
        "live_session": bool(is_today and OPEN_TIME <= local_now.time() <= CLOSE_TIME),
        "actionable": False, "status": "WAIT", "opening_range_bars": int(len(opening)),
    }
    if bars.empty:
        result.update(status="WAIT_FOR_BARS", message="Waiting for a completed 5-minute NSE candle.")
        return result
    result["current_price"] = round(float(bars.Close.iloc[-1]), 2)
    result["change_percent"] = round((float(bars.Close.iloc[-1]) / float(bars.Close.iloc[0]) - 1) * 100, 2) if float(bars.Close.iloc[0]) else 0
    required_bars = range_minutes // bar_minutes
    if len(opening) < required_bars:
        result.update(status="OPENING_RANGE_FORMING", message=f"Need all {range_minutes // bar_minutes} completed {interval} bars from 09:15 to {range_end.strftime('%H:%M')} IST.")
        return result
    or_high = float(opening.High.max())
    or_low = float(opening.Low.min())
    result.update(opening_range_high=round(or_high, 2), opening_range_low=round(or_low, 2),
                  opening_range_mid=round((or_high + or_low) / 2, 2))
    after = bars[bars.index.time >= range_end]
    triggers = after[after.Close > or_high]
    if triggers.empty:
        result.update(status="NO_BREAKOUT", message=f"No completed {interval} close above the {range_minutes}-minute opening range.")
        return result
    trigger = triggers.iloc[0]
    entry = float(trigger.Close)
    stop = or_low if stop_rule == "or_low" else (float(result["opening_range_mid"]) if stop_rule == "or_mid" else entry * (1 - stop_pct / 100))
    risk = entry - stop
    if risk <= 0:
        result.update(status="INVALID_RISK", message="Selected stop is not below the entry; choose another stop rule.")
        return result
    target = entry + float(target_r) * risk
    result.update(status="BREAKOUT", entry_price=round(entry, 2), entry_time=trigger.name.isoformat(),
                  stop_price=round(stop, 2), target_price=round(target, 2), risk_per_share=round(risk, 2),
                  reward_risk=float(target_r), stop_rule=stop_rule, target_r=float(target_r),
                  trigger_volume=int(trigger.Volume or 0),
                  volume_confirmed=bool(trigger.Volume >= opening.Volume.mean()),
                  actionable=bool(is_today and result["live_session"]),
                  range_minutes=range_minutes, interval=interval,
                  message="Historical breakout only; do not treat stale bars as an entry." if not is_today else "Rule-based opening-range breakout; confirm the price with your broker.")
    return result


def scan_opening_range(symbols: Optional[Iterable[str]] = None, limit: int = 30) -> Dict[str, Any]:
    candidates = [normalize_symbol(x) for x in (symbols or nse_universe(limit))]
    candidates = list(dict.fromkeys(candidates))[:min(max(int(limit), 1), 50)]
    results, errors = [], []
    # Bounded concurrency protects the free quote endpoint from request bursts.
    with ThreadPoolExecutor(max_workers=5) as pool:
        futures = {pool.submit(opening_range_setup, symbol): symbol for symbol in candidates}
        for future in as_completed(futures):
            symbol = futures[future]
            try:
                setup = future.result()
                if setup.get("status") == "BREAKOUT":
                    results.append(setup)
            except Exception as exc:
                errors.append({"symbol": symbol, "error": str(exc)})
    results.sort(key=lambda item: (not item.get("actionable", False), -item.get("change_percent", 0)))
    return {"exchange": "NSE", "currency": "INR", "source": DATA_SOURCE,
            "symbols_scanned": len(candidates), "matches": results, "errors": errors}


_live_scan_lock = threading.Lock()
_live_scan_cache: Dict[str, Any] = {"at": 0.0, "data": None}


def _live_candidate(symbol: str, frame: pd.DataFrame, now: datetime) -> Dict[str, Any]:
    """Score a completed-session intraday setup; this is a research signal, not a prediction."""
    frame = frame.dropna(subset=["Open", "High", "Low", "Close"]).copy()
    if frame.empty:
        raise ValueError("No intraday bars returned")
    if frame.index.tz is None:
        frame.index = frame.index.tz_localize(INDIA_TZ)
    else:
        frame.index = frame.index.tz_convert(INDIA_TZ)
    frame = frame.sort_index()
    frame = frame[(frame.index.time >= OPEN_TIME) & (frame.index.time < CLOSE_TIME)]
    if frame.empty:
        raise ValueError("No regular-session bars returned")
    session_date = frame.index[-1].date()
    bars = frame[frame.index.date == session_date]
    if session_date == now.date():
        bars = bars[bars.index + pd.Timedelta(minutes=BAR_MINUTES) <= now]
    if len(bars) < 5:
        raise ValueError("Not enough completed 5-minute bars")

    opening = bars[bars.index.time < (datetime.combine(now.date(), OPEN_TIME) + timedelta(minutes=15)).time()]
    if len(opening) < 3:
        raise ValueError("15-minute opening range is incomplete")
    close = bars["Close"].astype(float)
    high, low, volume = bars["High"].astype(float), bars["Low"].astype(float), bars["Volume"].fillna(0).astype(float)
    last, previous = float(close.iloc[-1]), float(close.iloc[-2])
    or_high, or_low = float(opening["High"].max()), float(opening["Low"].min())
    typical = (high + low + close) / 3
    total_volume = float(volume.sum())
    vwap = float((typical * volume).sum() / total_volume) if total_volume else float(close.mean())
    opening_volume_avg = float(opening["Volume"].mean())
    volume_ratio = float(volume.iloc[-1] / opening_volume_avg) if opening_volume_avg > 0 else 0.0
    ema9 = float(close.ewm(span=9, adjust=False).mean().iloc[-1])
    # Keep the breakout state active while price holds above the opening range;
    # requiring only a fresh cross on the latest candle would drop a still-valid setup.
    breakout = last > or_high
    trend_ok = last > vwap and last > ema9
    volume_ok = volume_ratio >= 1.2
    score = min(100, round((35 if last > or_high else 0) + (25 if trend_ok else 0) +
                           (20 if volume_ok else min(20, volume_ratio / 1.2 * 20)) +
                           (10 if close.iloc[-1] > close.iloc[max(0, len(close) - 4)] else 0) +
                           (10 if last > float(opening["Close"].iloc[-1]) else 0)))
    risk = max(last - or_low, last * 0.003)
    entry = round(last, 2)
    stop = round(last - risk, 2)
    target = round(last + 2 * risk, 2)
    session_live = session_date == now.date() and OPEN_TIME <= now.time() < CLOSE_TIME
    if not session_live:
        signal, state = "WAIT", "MARKET_CLOSED_OR_STALE"
    elif last < vwap and last < (or_high + or_low) / 2:
        signal, state = "SELL", "EXIT_WEAKNESS"
    elif breakout and trend_ok and volume_ok:
        signal, state = "BUY", "CONFIRMED_BREAKOUT"
    else:
        signal, state = "WAIT", "WATCH"
    reasons = []
    reasons.extend(["15m range breakout"] if last > or_high else ["below 15m range high"])
    reasons.append("above VWAP and EMA9" if trend_ok else "trend confirmation missing")
    reasons.append(f"volume {volume_ratio:.2f}x opening-bar average")
    cumulative_volume = volume.cumsum().replace(0, float("nan"))
    intraday_vwap = (typical * volume).cumsum() / cumulative_volume
    candles = [{"time": int(index.timestamp()), "open": round(float(row.Open), 2),
                "high": round(float(row.High), 2), "low": round(float(row.Low), 2),
                "close": round(float(row.Close), 2), "volume": int(row.Volume or 0),
                "vwap": round(float(intraday_vwap.loc[index]), 2) if pd.notna(intraday_vwap.loc[index]) else None}
               for index, row in bars.tail(75).iterrows()]
    return {"symbol": symbol, "exchange": "NSE", "currency": "INR", "signal": signal,
            "state": state, "score": score, "price": entry, "entry_price": entry,
            "stop_price": stop, "target_price": target, "vwap": round(vwap, 2),
            "opening_range_high": round(or_high, 2), "opening_range_low": round(or_low, 2),
            "volume_ratio": round(volume_ratio, 2), "change_percent": round((last / float(bars.Open.iloc[0]) - 1) * 100, 2),
            "as_of": bars.index[-1].isoformat(), "session_date": session_date.isoformat(),
            "market_session_live": session_live, "reasons": reasons, "candles": candles, "actionable": False}


def scan_live_opportunities(limit: int = 200, top: int = 10, force_refresh: bool = False) -> Dict[str, Any]:
    """Return a cached, ranked NIFTY-200 scan using available 5-minute Yahoo candles.

    Yahoo data is unofficial and may be delayed; a BUY/SELL label is informational only.
    """
    now = datetime.now(INDIA_TZ)
    market_open = now.weekday() < 5 and OPEN_TIME <= now.time() < CLOSE_TIME
    # Refresh frequently only during regular NSE hours. On weekends/after close,
    # keep the latest historical snapshot without hammering the unofficial provider.
    ttl_seconds = 60 if market_open else 6 * 60 * 60
    now_epoch = time_module.monotonic()
    if not force_refresh and _live_scan_cache["data"] and now_epoch - _live_scan_cache["at"] < ttl_seconds:
        return {**_live_scan_cache["data"], "cache_age_seconds": int(now_epoch - _live_scan_cache["at"])}
    with _live_scan_lock:
        now_epoch = time_module.monotonic()
        if not force_refresh and _live_scan_cache["data"] and now_epoch - _live_scan_cache["at"] < ttl_seconds:
            return {**_live_scan_cache["data"], "cache_age_seconds": int(now_epoch - _live_scan_cache["at"])}
        candidates = nse_universe(min(max(int(limit), 1), 200))
        tickers = [f"{symbol}.NS" for symbol in candidates]
        # Keep the latest regular session available when the exchange is closed (e.g. weekends).
        # Older candles are marked non-live below and can never become BUY/SELL signals.
        data = yf.download(tickers=tickers, period="5d", interval="5m", auto_adjust=True,
                           group_by="ticker", threads=True, progress=False, prepost=False,
                           timeout=20, multi_level_index=True)
        results, errors = [], []
        if data is not None and not data.empty:
            for symbol in candidates:
                ticker = f"{symbol}.NS"
                try:
                    if isinstance(data.columns, pd.MultiIndex):
                        if ticker not in data.columns.get_level_values(0):
                            raise ValueError("No bars in batch response")
                        bars = data[ticker]
                    else:
                        bars = data
                    results.append(_live_candidate(symbol, bars, now))
                except Exception as exc:
                    errors.append({"symbol": symbol, "error": str(exc)})
        else:
            errors = [{"symbol": symbol, "error": "No intraday data returned by provider"} for symbol in candidates]
        results.sort(key=lambda row: (row["signal"] != "BUY", row["signal"] == "SELL", -row["score"], -row["change_percent"]))
        payload = {"exchange": "NSE", "currency": "INR", "source": DATA_SOURCE,
                   "universe": "Configured NIFTY 200 symbols", "symbols_scanned": len(candidates),
                   "symbols_with_data": len(results),
                   "data_status": "unavailable" if not results else ("partial" if errors else "available"),
                   "as_of": max((item["as_of"] for item in results), default=None),
                   "generated_at": now.isoformat(), "market_open": market_open,
                   "refresh_interval_seconds": ttl_seconds,
                   "top": results[:min(max(int(top), 1), 10)], "buy_count": sum(x["signal"] == "BUY" for x in results),
                   "sell_count": sum(x["signal"] == "SELL" for x in results), "errors": errors,
                   "actionable": False,
                   "disclaimer": "Indicative technical signals only. Yahoo data is unofficial and may be delayed; confirm with a licensed live feed and broker. No signal guarantees profit."}
        _live_scan_cache.update(at=time_module.monotonic(), data=payload)
        return {**payload, "cache_age_seconds": 0}


def daily_technical_setup(symbol: str) -> Dict[str, Any]:
    """Compute simple daily-close setups using adjusted NSE daily bars."""
    clean = normalize_symbol(symbol)
    frame = yf.Ticker(f"{clean}.NS").history(period="9mo", interval="1d", auto_adjust=True)
    if frame is None or len(frame) < 25:
        raise ValueError(f"Insufficient NSE daily history for {clean}")
    if frame.index.tz is None:
        frame.index = frame.index.tz_localize(INDIA_TZ)
    else:
        frame.index = frame.index.tz_convert(INDIA_TZ)
    local_now = datetime.now(INDIA_TZ)
    if frame.index[-1].date() == local_now.date() and local_now.time() < time(15, 45):
        frame = frame.iloc[:-1]
    if len(frame) < 25:
        raise ValueError(f"Insufficient completed daily bars for {clean}")
    close = frame["Close"].dropna()
    volume = frame["Volume"].reindex(close.index).fillna(0)
    latest, previous = float(close.iloc[-1]), float(close.iloc[-2])
    high20 = float(close.iloc[-21:-1].max())
    ma20 = float(close.rolling(20).mean().iloc[-1])
    average_volume = float(volume.iloc[-21:-1].mean())
    delta = close.diff()
    gain = delta.clip(lower=0).rolling(14).mean()
    loss = (-delta.clip(upper=0)).rolling(14).mean()
    relative_strength = gain.iloc[-1] / loss.iloc[-1] if loss.iloc[-1] else 100
    rsi = float(100 - (100 / (1 + relative_strength)))
    setups = []
    if latest > high20:
        setups.append("20_DAY_CLOSE_BREAKOUT")
    if previous <= float(close.rolling(20).mean().iloc[-2]) and latest > ma20:
        setups.append("MA20_RECLAIM")
    if rsi < 30:
        setups.append("RSI_OVERSOLD")
    return {"symbol": clean, "exchange": "NSE", "currency": "INR", "session_date": close.index[-1].date().isoformat(),
            "close": round(latest, 2), "change_pct": round((latest / previous - 1) * 100, 2) if previous else 0,
            "ma20": round(ma20, 2), "rsi14": round(rsi, 2), "volume": int(volume.iloc[-1]),
            "volume_vs_20d": round(float(volume.iloc[-1]) / average_volume, 2) if average_volume else None,
            "setups": setups, "source": DATA_SOURCE}


def scan_daily_setups(symbols: Optional[Iterable[str]] = None, limit: int = 50) -> Dict[str, Any]:
    candidates = [normalize_symbol(x) for x in (symbols or nse_universe(limit))]
    candidates = list(dict.fromkeys(candidates))[:min(max(int(limit), 1), 200)]
    results, errors = [], []
    with ThreadPoolExecutor(max_workers=5) as pool:
        futures = {pool.submit(daily_technical_setup, symbol): symbol for symbol in candidates}
        for future in as_completed(futures):
            symbol = futures[future]
            try:
                result = future.result()
                if result["setups"]:
                    results.append(result)
            except Exception as exc:
                errors.append({"symbol": symbol, "error": str(exc)})
    results.sort(key=lambda row: ("20_DAY_CLOSE_BREAKOUT" not in row["setups"], -(row["volume_vs_20d"] or 0)))
    return {"exchange": "NSE", "currency": "INR", "source": DATA_SOURCE,
            "symbols_scanned": len(candidates), "matches": results, "errors": errors}


def replay_opening_range(symbol: str, max_sessions: int = 60, range_minutes: int = 15,
                         target_r: float = 2.0, stop_rule: str = "or_low", stop_pct: float = 1.0) -> Dict[str, Any]:
    clean = normalize_symbol(symbol)
    if range_minutes not in (5, 10, 15, 20, 30, 45, 60) or stop_rule not in ("or_low", "or_mid", "percent"):
        raise ValueError("Invalid replay parameters")
    if not 1 <= float(target_r) <= 5 or not 0.1 <= float(stop_pct) <= 20:
        raise ValueError("Target R must be 1–5 and percent stop must be 0.1–20%")
    frame = _intraday(clean, period="60d")
    outcomes = {"target": 0, "stop": 0, "close": 0, "no_setup": 0}
    trades = []
    dates = sorted(set(frame.index.date))[-max(1, min(int(max_sessions), 60)):]
    for day in dates:
        session = frame[frame.index.date == day]
        range_end = (datetime.combine(datetime.today(), OPEN_TIME) + timedelta(minutes=range_minutes)).time()
        opening = session[(session.index.time >= OPEN_TIME) & (session.index.time < range_end)]
        after = session[session.index.time >= range_end]
        if len(opening) < range_minutes // BAR_MINUTES:
            continue
        high, low = float(opening.High.max()), float(opening.Low.min())
        triggers = after[after.Close > high]
        if triggers.empty:
            outcomes["no_setup"] += 1
            continue
        trigger = triggers.iloc[0]
        entry = float(trigger.Close)
        stop = low if stop_rule == "or_low" else ((high + low) / 2 if stop_rule == "or_mid" else entry * (1 - stop_pct / 100))
        risk = entry - stop
        if risk <= 0:
            outcomes["no_setup"] += 1
            continue
        target = entry + float(target_r) * risk
        outcome, exit_price = "close", float(session.Close.iloc[-1])
        for _, bar in session[session.index > trigger.name].iterrows():
            # Conservative tie-break: if both levels trade in one candle, count stop first.
            if float(bar.Low) <= stop:
                outcome, exit_price = "stop", stop
                break
            if float(bar.High) >= target:
                outcome, exit_price = "target", target
                break
        outcomes[outcome] += 1
        trades.append({"date": day.isoformat(), "entry": round(entry, 2), "exit": round(exit_price, 2),
                       "outcome": outcome, "r_multiple": round((exit_price - entry) / risk, 3)})
    completed = len(trades)
    return {"symbol": clean, "exchange": "NSE", "currency": "INR", "rule": f"{range_minutes}-minute opening range; close breakout; {stop_rule} stop; {target_r}R target",
            "source": DATA_SOURCE, "sessions_checked": len(dates), "trades": completed,
            "outcomes": outcomes, "win_rate_pct": round(outcomes["target"] / completed * 100, 2) if completed else None,
            "average_r": round(sum(t["r_multiple"] for t in trades) / completed, 3) if completed else None,
            "historical_only": True, "warning": "Historical results are not a prediction and omit slippage, fees, taxes and market impact.",
            "history": trades[-20:]}

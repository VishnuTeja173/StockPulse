"""Scanners: ORB (two-stage, trusted charts only; small Yahoo gaps filled), daily setups, and ranked live signals."""
import threading
import time as time_module
from datetime import datetime
from typing import Any, Dict, List, Optional

import pandas as pd

from app.core.cache import Cache
from app.domains.trading import rules, setups
from app.domains.trading.timemachine import MAX_GAP_BARS
from app.market import calendar, data_provider, universe
from app.market.indicators import ema, session_vwap

DATA_SOURCE = data_provider.DATA_SOURCE
_daily_cache = Cache(maxsize=32, ttl=900)
_live_cache = Cache(maxsize=8, ttl=6 * 3600)
_live_lock = threading.Lock()


def _universe(index: str, limit: int, symbols: Optional[List[str]] = None) -> List[str]:
    if symbols:
        return list(dict.fromkeys(universe.normalize_symbol(s) for s in symbols))[:limit]
    members = universe.index_members(index)
    if not members:
        raise ValueError(f"Unknown index '{index}'")
    return members[:limit]


def _slot(t, bar_minutes: int = 5) -> int:
    open_t = calendar.DEFAULT_OPEN
    return ((t.hour * 60 + t.minute) - (open_t.hour * 60 + open_t.minute)) // bar_minutes


def _fill_gaps(bars: pd.DataFrame, now: datetime, range_minutes: int = 15,
               bar_minutes: int = 5) -> Optional[pd.DataFrame]:
    """The session's bars with small Yahoo gaps filled, or None if the chart can't be trusted.

    Usable when the opening range is complete, the latest completed bar is present (the data is
    fresh) and at most MAX_GAP_BARS bars in between are missing. Missing bars become flat bars at
    the previous close with zero volume, so they can never create a breakout on their own."""
    if bars.empty:
        return None
    expected_last = min(int(_slot(now.time(), bar_minutes)) - 1, 74)
    slots = [_slot(t, bar_minutes) for t in bars.index.time]
    or_bars = range_minutes // bar_minutes
    if slots[0] != 0 or slots[-1] < expected_last or len(set(slots)) != len(slots):
        return None
    if set(range(or_bars)) - set(slots):
        return None
    missing = sorted(set(range(slots[-1] + 1)) - set(slots))
    if len(missing) > MAX_GAP_BARS:
        return None
    if not missing:
        return bars
    rows = []
    by_slot = dict(zip(slots, bars.itertuples()))
    day = bars.index[0]
    for i in range(slots[-1] + 1):
        if i in by_slot:
            row = by_slot[i]
            rows.append((row.Index, row.Open, row.High, row.Low, row.Close, row.Volume))
        else:
            prev_close = rows[-1][4]
            ts = day + pd.Timedelta(minutes=bar_minutes * i)
            rows.append((ts, prev_close, prev_close, prev_close, prev_close, 0.0))
    filled = pd.DataFrame([r[1:] for r in rows], index=pd.DatetimeIndex([r[0] for r in rows]),
                          columns=["Open", "High", "Low", "Close", "Volume"])
    filled.attrs["gaps_filled"] = len(missing)
    return filled


def scan_orb(index: str = universe.DEFAULT_INDEX, limit: int = 200, symbols: Optional[List[str]] = None,
             settings: Optional[rules.RiskSettings] = None, now: Optional[datetime] = None,
             range_minutes: int = 15, stop_rule: str = "or_mid", target_r: float = 2.0) -> Dict[str, Any]:
    """Stage 1: one batched 5-minute download, screen on last close vs the opening-range high.
    Stage 2: confirm with the full bar set (charts with stale data or big gaps are skipped), most traded first."""
    settings = settings or rules.RiskSettings()
    now = calendar.as_ist(now or calendar.now_ist())
    window = settings.window()
    day_window = rules.session_window(now.date(), window)
    base = {"exchange": "NSE", "currency": "INR", "source": DATA_SOURCE, "index": index,
            "generated_at": now.isoformat(timespec="seconds"), "matches": [], "watching": [], "errors": []}
    if day_window is None:
        return {**base, "refused": True, "reason": calendar.market_status(now)["state"].replace("_", " ").title()
                + ": the ORB scan only runs during an NSE session."}
    earliest = setups._plus(calendar.DEFAULT_OPEN, range_minutes + 5)
    if now.time() < earliest:
        return {**base, "refused": True, "reason": f"Too early: the scan runs from {earliest.strftime('%H:%M')} IST, "
                                                   "after the opening range and one more bar complete."}
    if now.time() > day_window.no_entries_after:
        return {**base, "refused": True, "reason": f"Past {day_window.no_entries_after.strftime('%H:%M')} IST: "
                                                   "no new entries, so no ORB scan."}
    candidates = _universe(index, limit, symbols)
    frames = data_provider.batch_intraday(candidates, period="1d", interval="5m")
    stage1, errors = [], []
    for symbol in candidates:
        bars = frames.get(symbol)
        if bars is None or bars.empty:
            errors.append({"symbol": symbol, "error": "no bars"})
            continue
        session_date, done, is_today = setups.completed_session_bars(bars, now, 5)
        if not is_today or done.empty:
            errors.append({"symbol": symbol, "error": "no bars today"})
            continue
        opening = done[done.index.time < setups._plus(calendar.DEFAULT_OPEN, range_minutes)]
        if len(opening) < range_minutes // 5:
            continue
        if float(done.Close.max()) > float(opening.High.max()):
            traded_value = float((done.Close * done.Volume).sum())
            stage1.append((traded_value, symbol, done))
    stage1.sort(reverse=True)
    matches, watching, incomplete, gap_filled = [], [], 0, 0
    for _, symbol, done in stage1:
        chart = _fill_gaps(done, now, range_minutes)
        if chart is None:
            incomplete += 1
            continue
        gaps = chart.attrs.get("gaps_filled", 0)
        gap_filled += bool(gaps)
        result = setups.evaluate_intraday_setup(chart, now, symbol=symbol, range_minutes=range_minutes,
                                                stop_rule=stop_rule, target_r=target_r,
                                                min_volume_x=settings.min_volume_x, window=window)
        result.pop("candles", None)
        if gaps:
            result["gaps_filled"] = gaps
        (matches if result["status"] == "TRIGGERED" else watching).append(result)
    matches.sort(key=lambda r: (not r.get("actionable"), r.get("entry_time") or ""))
    partial = bool(errors) or incomplete > 0
    return {**base, "refused": False, "symbols_scanned": len(candidates), "stage1_candidates": len(stage1),
            "incomplete_charts": incomplete, "gap_filled_charts": gap_filled, "partial": partial,
            "data_status": "partial" if partial else "complete",
            "matches": matches, "watching": watching[:20], "errors": errors[:50]}


def scan_daily(index: str = universe.DEFAULT_INDEX, limit: int = 200, symbols: Optional[List[str]] = None,
               now: Optional[datetime] = None, min_price: float = 50.0, min_traded_value_inr: float = 5e7) -> Dict:
    """Daily-close setups with the liquidity floor, from one batched download."""
    now = calendar.as_ist(now or calendar.now_ist())
    candidates = _universe(index, limit, symbols)
    key = ("daily", index, tuple(candidates), now.date().isoformat(), now.hour >= 16)
    cached = _daily_cache.get(key)
    if cached is not None:
        return cached
    data = data_provider.batch_daily_closes(candidates, period="9mo")
    matches, errors, illiquid = [], [], 0
    session_over = not calendar.is_market_open(now) and now.time() >= calendar.DEFAULT_CLOSE
    for symbol in candidates:
        ticker = f"{symbol}.NS"
        try:
            close = data["Close"][ticker].dropna()
            volume = data["Volume"][ticker].reindex(close.index).fillna(0)
        except (KeyError, TypeError):
            errors.append({"symbol": symbol, "error": "no daily bars"})
            continue
        if len(close) and close.index[-1].date() == now.date() and not session_over:
            close, volume = close.iloc[:-1], volume.iloc[:-1]  # today's bar is not complete yet
        if len(close) < 30:
            errors.append({"symbol": symbol, "error": "not enough history"})
            continue
        traded = float((close.iloc[-20:] * volume.iloc[-20:]).mean())
        if not setups.liquidity_ok(float(close.iloc[-1]), traded, min_price, min_traded_value_inr):
            illiquid += 1
            continue
        tags, numbers = setups.find_daily_setups(close.tolist())
        if tags:
            avg_vol = float(volume.iloc[-21:-1].mean())
            matches.append({"symbol": symbol, "name": universe.company_name(symbol),
                            "session_date": close.index[-1].date().isoformat(), "close": round(float(close.iloc[-1]), 2),
                            "change_pct": round((float(close.iloc[-1]) / float(close.iloc[-2]) - 1) * 100, 2),
                            "setups": tags, "labels": [setups.DAILY_SETUP_LABELS[t] for t in tags],
                            "avg_traded_value_cr": round(traded / 1e7, 2),
                            "volume_vs_20d": round(float(volume.iloc[-1]) / avg_vol, 2) if avg_vol else None,
                            **numbers})
    matches.sort(key=lambda r: ("breakout_20d" not in r["setups"], -(r["volume_vs_20d"] or 0)))
    result = {"exchange": "NSE", "currency": "INR", "source": DATA_SOURCE, "index": index,
              "symbols_scanned": len(candidates), "illiquid_skipped": illiquid, "matches": matches,
              "errors": errors[:50], "partial": bool(errors), "filters": {"min_price": min_price,
                                                                          "min_traded_value_cr": min_traded_value_inr / 1e7}}
    _daily_cache.set(key, result)
    return result


def _live_candidate(symbol: str, bars: pd.DataFrame, now: datetime) -> Dict[str, Any]:
    """Score the latest session; a research signal, not a prediction."""
    session_date, bars, is_today = setups.completed_session_bars(bars, now, 5)
    if len(bars) < 5:
        raise ValueError("Not enough completed 5-minute bars")
    opening = bars[bars.index.time < setups._plus(calendar.DEFAULT_OPEN, 15)]
    if len(opening) < 3:
        raise ValueError("15-minute opening range is incomplete")
    close = bars["Close"].astype(float)
    volume = bars["Volume"].fillna(0).astype(float)
    last = float(close.iloc[-1])
    or_high, or_low = float(opening["High"].max()), float(opening["Low"].min())
    vwap = float(session_vwap(bars).iloc[-1])
    opening_volume = float(opening["Volume"].mean())
    volume_ratio = float(volume.iloc[-1] / opening_volume) if opening_volume > 0 else 0.0
    ema9 = float(ema(close, 9).iloc[-1])
    trend_ok = last > vwap and last > ema9
    volume_ok = volume_ratio >= 1.2
    score = min(100, round((35 if last > or_high else 0) + (25 if trend_ok else 0) +
                           (20 if volume_ok else min(20, volume_ratio / 1.2 * 20)) +
                           (10 if close.iloc[-1] > close.iloc[max(0, len(close) - 4)] else 0) +
                           (10 if last > float(opening["Close"].iloc[-1]) else 0)))
    live = is_today and calendar.is_market_open(now)
    if not live:
        signal, state = "WAIT", "MARKET_CLOSED_OR_STALE"
    elif last < vwap and last < (or_high + or_low) / 2:
        signal, state = "WEAK", "BELOW_VWAP_AND_OR_MID"
    elif last > or_high and trend_ok and volume_ok:
        signal, state = "STRONG", "CONFIRMED_BREAKOUT"
    else:
        signal, state = "WATCH", "WATCH"
    reasons = ["above the 15m range high" if last > or_high else "below the 15m range high",
               "above VWAP and EMA9" if trend_ok else "trend confirmation missing",
               f"volume {volume_ratio:.2f}x the opening-bar average"]
    return {"symbol": symbol, "name": universe.company_name(symbol), "signal": signal, "state": state,
            "score": score, "price": round(last, 2), "vwap": round(vwap, 2),
            "opening_range_high": round(or_high, 2), "opening_range_low": round(or_low, 2),
            "volume_ratio": round(volume_ratio, 2),
            "change_percent": round((last / float(bars.Open.iloc[0]) - 1) * 100, 2),
            "as_of": bars.index[-1].isoformat(), "session_date": session_date.isoformat(),
            "market_session_live": live, "reasons": reasons}


def scan_live(index: str = universe.DEFAULT_INDEX, limit: int = 200, top: int = 10, force: bool = False) -> Dict:
    """Ranked intraday signals (cached 60 s in session, 6 h otherwise)."""
    now = calendar.now_ist()
    live = calendar.is_market_open(now)
    key = ("live", index, limit)
    ttl = 60 if live else 6 * 3600
    cached = _live_cache.get(key)
    if cached and not force and time_module.monotonic() - cached["_at"] < ttl:
        return {**cached["data"], "cache_age_seconds": int(time_module.monotonic() - cached["_at"])}
    with _live_lock:
        candidates = _universe(index, limit)
        frames = data_provider.batch_intraday(candidates, period="5d", interval="5m")
        results, errors = [], []
        for symbol in candidates:
            if symbol not in frames:
                errors.append({"symbol": symbol, "error": "no bars"})
                continue
            try:
                results.append(_live_candidate(symbol, frames[symbol], now))
            except ValueError as exc:
                errors.append({"symbol": symbol, "error": str(exc)})
        order = {"STRONG": 0, "WATCH": 1, "WAIT": 2, "WEAK": 3}
        results.sort(key=lambda r: (order.get(r["signal"], 9), -r["score"], -r["change_percent"]))
        data = {"exchange": "NSE", "currency": "INR", "source": DATA_SOURCE, "index": index,
                "symbols_scanned": len(candidates), "symbols_with_data": len(results),
                "data_status": "unavailable" if not results else ("partial" if errors else "complete"),
                "as_of": max((r["as_of"] for r in results), default=None),
                "generated_at": now.isoformat(timespec="seconds"), "market": calendar.market_status(now),
                "refresh_interval_seconds": ttl, "top": results[:top],
                "strong_count": sum(r["signal"] == "STRONG" for r in results),
                "weak_count": sum(r["signal"] == "WEAK" for r in results), "errors": errors[:50],
                "disclaimer": "Indicative ranking only. Yahoo data is unofficial and may be delayed; "
                              "it is not a buy or sell recommendation."}
        _live_cache.set(key, {"_at": time_module.monotonic(), "data": data})
        return {**data, "cache_age_seconds": 0}

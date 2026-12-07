"""Intraday ORB/level setups and daily setup tags (pure functions over bar frames).

Bars are IST-indexed, regular-session pandas frames (Open/High/Low/Close/Volume) whose index
is each bar's *start* time. A bar is complete once start + bar length <= now.
"""
from datetime import datetime, time, timedelta
from typing import Any, Dict, List, Optional, Sequence

import pandas as pd

from app.market import calendar
from app.market.indicators import session_vwap, wilder_rsi
from app.domains.trading import rules

RANGE_CHOICES = (5, 10, 15, 20, 30, 45, 60)


def _plus(t: time, minutes: int) -> time:
    return (datetime.combine(datetime(2000, 1, 3), t) + timedelta(minutes=minutes)).time()


def completed_session_bars(frame: pd.DataFrame, now: datetime, bar_minutes: int):
    """(session_date, bars of the latest session that are complete at `now`, is_today)."""
    now = calendar.as_ist(now)
    session_date = frame.index[-1].date()
    bars = frame[frame.index.date == session_date]
    is_today = session_date == now.date()
    if is_today:
        bars = bars[bars.index + pd.Timedelta(minutes=bar_minutes) <= now]
    return session_date, bars, is_today


def _candles(bars: pd.DataFrame) -> List[dict]:
    vwap = session_vwap(bars) if not bars.empty else pd.Series(dtype=float)
    return [{"time": int(idx.timestamp()), "open": round(float(r.Open), 2), "high": round(float(r.High), 2),
             "low": round(float(r.Low), 2), "close": round(float(r.Close), 2), "volume": int(r.Volume or 0),
             "vwap": round(float(vwap.loc[idx]), 2) if pd.notna(vwap.loc[idx]) else None}
            for idx, r in bars.iterrows()]


def evaluate_intraday_setup(frame: pd.DataFrame, now: datetime, *, symbol: str, setup: str = "orb",
                            level: Optional[float] = None, range_minutes: int = 15, interval: str = "5m",
                            stop_rule: str = "or_mid", stop_pct: float = 1.0, stop_price: Optional[float] = None,
                            atr_k: float = 1.0, target_r: float = 2.0, min_volume_x: float = 0.0,
                            window: Optional[rules.Window] = None) -> Dict[str, Any]:
    """Opening-range breakout (or user level) state machine for the latest session.

    States: NOT_OPEN, OR_FORMING, WAITING, TRIGGERED, EXPIRED.
    The trigger is the first *completed* bar that *closes* above the level (a wick or an equal
    close does not count) and ends inside the entry window. One trigger per day.
    """
    if interval not in ("1m", "5m"):
        raise ValueError("Interval must be 1m or 5m")
    bar_minutes = int(interval[:-1])
    if range_minutes not in RANGE_CHOICES or range_minutes % bar_minutes:
        raise ValueError("Opening range must be 5, 10, 15, 20, 30, 45 or 60 minutes and align to the candles")
    if setup not in ("orb", "level"):
        raise ValueError("Setup must be orb or level")
    if setup == "level" and (level is None or level <= 0):
        raise ValueError("A level setup needs a positive trigger level")
    now = calendar.as_ist(now)
    window = window or rules.window_from()
    session_date, bars, is_today = completed_session_bars(frame, now, bar_minutes)
    day_window = rules.session_window(session_date, window) or window
    bounds = calendar.session_bounds(session_date)
    open_t = bounds.open if bounds else calendar.DEFAULT_OPEN
    or_end = _plus(open_t, range_minutes)
    live = bool(is_today and calendar.is_market_open(now))
    result: Dict[str, Any] = {
        "symbol": symbol, "setup": setup, "exchange": "NSE", "currency": "INR",
        "session_date": session_date.isoformat(), "is_today": is_today, "live_session": live,
        "as_of": bars.index[-1].isoformat() if not bars.empty else None,
        "range_minutes": range_minutes, "interval": interval, "stop_rule": stop_rule, "target_r": target_r,
        "window": {"no_entries_before": day_window.no_entries_before.strftime("%H:%M"),
                   "no_entries_after": day_window.no_entries_after.strftime("%H:%M"),
                   "flat_by": day_window.flat_by.strftime("%H:%M")},
        "actionable": False, "status": "NOT_OPEN", "candles": _candles(bars),
    }
    if not is_today:
        status = calendar.market_status(now)
        result["message"] = (f"Market not open now ({status['state'].replace('_', ' ').lower()}); "
                             f"showing the last session ({session_date}) for study only.")
    if bars.empty:
        result.update(status="NOT_OPEN" if not is_today else "OR_FORMING",
                      message=result.get("message") or "Waiting for the first completed candle.")
        return result
    last = float(bars.Close.iloc[-1])
    result["current_price"] = round(last, 2)
    result["change_percent"] = round((last / float(bars.Open.iloc[0]) - 1) * 100, 2)
    opening = bars[bars.index.time < or_end]
    needed = range_minutes // bar_minutes
    if len(opening) >= needed:
        or_high, or_low = float(opening.High.max()), float(opening.Low.min())
        result.update(opening_range_high=round(or_high, 2), opening_range_low=round(or_low, 2),
                      opening_range_mid=round((or_high + or_low) / 2, 2))
    else:
        or_high = or_low = None
        if setup == "orb" or stop_rule in ("or_mid", "or_low"):
            result.update(status="OR_FORMING" if is_today else "NOT_OPEN",
                          message=result.get("message") or
                          f"Opening range forms until {or_end.strftime('%H:%M')} IST "
                          f"({len(opening)}/{needed} bars complete).")
            return result
    trigger_level = or_high if setup == "orb" else float(level)
    result["level"] = round(trigger_level, 2)
    earliest_end = max(or_end, day_window.no_entries_before) if setup == "orb" else day_window.no_entries_before
    bar_end = bars.index + pd.Timedelta(minutes=bar_minutes)
    in_window = (bar_end.time >= earliest_end) & (bar_end.time <= day_window.no_entries_after)
    candidates = bars[in_window & (bars.Close > trigger_level)]
    or_volume = float(opening.Volume.mean()) if len(opening) else 0.0
    trigger = None
    for idx, bar in candidates.iterrows():
        volume_x = float(bar.Volume) / or_volume if or_volume > 0 else None
        if min_volume_x > 0 and (volume_x is None or volume_x < min_volume_x):
            continue  # volume gate: this close does not count
        trigger = (idx, bar, volume_x)
        break
    past_window = (not is_today) or now.time() > day_window.no_entries_after or not live
    if trigger is None:
        distance = trigger_level - last
        result.update(distance_inr=round(distance, 2), distance_pct=round(distance / last * 100, 2) if last else None)
        if past_window:
            result.update(status="EXPIRED", message=result.get("message") or
                          "No qualifying close above the level inside the entry window today.")
        else:
            above = " (price is above it but no completed close in the window yet)" if distance < 0 else ""
            result.update(status="WAITING",
                          message=f"Waiting for a completed {interval} close above ₹{trigger_level:.2f}; "
                                  f"₹{abs(distance):.2f} away{above}.")
        return result
    idx, bar, volume_x = trigger
    entry = float(bar.Close)
    upto = bars[bars.index <= idx]
    atr_value = None
    if stop_rule == "atr":
        atr_value, atr_bars = rules.atr_of_bars(upto.High.tolist(), upto.Low.tolist(), upto.Close.tolist())
        result["atr"] = {"value": round(atr_value, 4), "bars": atr_bars}
    result.update(entry_time=idx.isoformat(), trigger_volume=int(bar.Volume or 0),
                  volume_x=round(volume_x, 2) if volume_x is not None else None,
                  volume_confirmed=bool(volume_x is not None and volume_x >= max(1.0, min_volume_x)))
    try:
        plan = rules.compute_plan(entry, stop_rule, or_high=or_high, or_low=or_low, stop_pct=stop_pct,
                                  stop_price=stop_price, atr=atr_value, atr_k=atr_k, target_r=target_r)
    except rules.PlanError as exc:
        result.update(status="TRIGGERED", plan_error=str(exc), entry_price=round(entry, 2),
                      message=f"Triggered, but the plan is refused: {exc}")
        return result
    window_ok = rules.entry_window_state(now, window)["allowed"]
    result.update(status="TRIGGERED", entry_price=plan["entry"], stop_price=plan["stop"],
                  target_price=plan["target"], risk_per_share=plan["risk_per_share"],
                  reward_risk=plan["reward_risk"], stop_label=plan["stop_label"],
                  actionable=bool(live and window_ok),
                  message=("Rule-based trigger; confirm the price with your broker before acting."
                           if live and window_ok else
                           "Triggered earlier; the entry window is closed for new paper entries."
                           if is_today else "Historical trigger from the last session (study only)."))
    return result


# ---------------------------------------------------------------- daily setups (the skill's scanner)

DAILY_SETUP_LABELS = {
    "breakout_20d": "20-day closing-high breakout",
    "bull_flag": "Bull flag",
    "reclaim_ma20": "Reclaimed the 20-day average",
    "oversold": "Oversold (RSI under 30)",
    "oversold_bounce": "Oversold bounce",
}


def _wilder(closes: Sequence[float], n: int = 14) -> Optional[float]:
    if len(closes) <= n:
        return None
    return float(wilder_rsi(pd.Series(list(closes), dtype=float), n).iloc[-1])


def find_daily_setups(closes: Sequence[float]) -> tuple:
    """closes (oldest first, at least 30 complete daily bars) -> (setup keys, numbers)."""
    c = [float(x) for x in closes]
    if len(c) < 30:
        return [], {}
    last = c[-1]
    hi20 = max(c[-21:-1])
    ma20 = sum(c[-20:]) / 20.0
    ma20_prev = sum(c[-21:-1]) / 20.0
    run = c[-6] / c[-16] - 1
    rng5 = (max(c[-5:]) - min(c[-5:])) / last
    rsi_now, rsi_prev = _wilder(c), _wilder(c[:-1])
    tags = []
    if last > hi20:
        tags.append("breakout_20d")
    if run > 0.10 and rng5 < 0.05:
        tags.append("bull_flag")
    if c[-2] < ma20_prev and last > ma20:
        tags.append("reclaim_ma20")
    if rsi_now is not None and rsi_now < 30:
        tags.append("oversold")
    if rsi_prev is not None and rsi_prev < 30 and last > c[-2]:
        tags.append("oversold_bounce")
    return tags, {"rsi14": round(rsi_now, 2) if rsi_now is not None else None,
                  "rsi_prev": round(rsi_prev, 2) if rsi_prev is not None else None,
                  "high20": round(hi20, 2), "ma20": round(ma20, 2), "run_pct": round(run * 100, 2),
                  "range5_pct": round(rng5 * 100, 2)}


def liquidity_ok(close: float, avg_traded_value_inr: float, min_price: float = 50.0,
                 min_traded_value_inr: float = 5e7) -> bool:
    """NSE adaptation of the skill's $5 / 1M-share floor: price >= ₹50 and 20-day average
    traded value >= ₹5 crore."""
    return close >= min_price and avg_traded_value_inr >= min_traded_value_inr

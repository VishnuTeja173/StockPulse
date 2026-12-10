"""The evidence pack for one stock: every number the agent reasons over, computed here.

Claude never sees raw ticks and never invents a level: it reads this dossier (multi-timeframe trend,
opening range, VWAP, swing levels, pivots, candles, volume, daily structure, news) and every price it
proposes is checked against it.
"""
import logging
from datetime import datetime
from typing import Any, Dict, List, Optional

import numpy as np
import pandas as pd

from app.domains.trading import setups
from app.market import calendar, data_provider, universe
from app.market.indicators import atr, ema, last_rsi, session_vwap, sma

log = logging.getLogger("stockpulse.agent.dossier")


def _r(value: Optional[float], nd: int = 2) -> Optional[float]:
    if value is None or not np.isfinite(value):
        return None
    return round(float(value), nd)


def candle_patterns(bars: pd.DataFrame) -> List[str]:
    """Simple, checkable reads of the last completed candles (5-minute)."""
    if len(bars) < 3:
        return []
    out = []
    o, h, lo_, c = (bars[k].astype(float) for k in ("Open", "High", "Low", "Close"))
    body = (c - o).abs()
    rng = (h - lo_).replace(0, np.nan)
    last, prev = -1, -2
    if c.iloc[last] > o.iloc[last] and o.iloc[prev] > c.iloc[prev] and c.iloc[last] >= o.iloc[prev] \
            and o.iloc[last] <= c.iloc[prev]:
        out.append("bullish engulfing on the last candle")
    lower_wick = min(o.iloc[last], c.iloc[last]) - lo_.iloc[last]
    upper_wick = h.iloc[last] - max(o.iloc[last], c.iloc[last])
    if rng.iloc[last] and lower_wick > 2 * body.iloc[last] and upper_wick < body.iloc[last]:
        out.append("hammer (long lower wick: buyers defended the low)")
    if rng.iloc[last] and upper_wick > 2 * body.iloc[last] and lower_wick < body.iloc[last]:
        out.append("shooting star (long upper wick: selling into strength)")
    if h.iloc[last] < h.iloc[prev] and lo_.iloc[last] > lo_.iloc[prev]:
        out.append("inside bar (pause; a break of its high/low shows direction)")
    if (c.iloc[-3:] > o.iloc[-3:]).all() and (c.diff().iloc[-2:] > 0).all():
        out.append("three rising green candles")
    if (c.iloc[-3:] < o.iloc[-3:]).all():
        out.append("three red candles (selling pressure)")
    if rng.iloc[last] and body.iloc[last] / rng.iloc[last] < 0.1:
        out.append("doji (indecision)")
    return out


def swing_levels(bars: pd.DataFrame, price: float, width: int = 3, count: int = 3) -> Dict[str, List[float]]:
    """Recent swing highs above the price (resistance) and swing lows below it (support)."""
    highs, lows = bars["High"].astype(float).values, bars["Low"].astype(float).values
    res, sup = [], []
    for i in range(width, len(bars) - width):
        window_h, window_l = highs[i - width:i + width + 1], lows[i - width:i + width + 1]
        if highs[i] == window_h.max() and highs[i] > price:
            res.append(highs[i])
        if lows[i] == window_l.min() and lows[i] < price:
            sup.append(lows[i])

    def cluster(levels: List[float], reverse: bool) -> List[float]:
        out: List[float] = []
        for level in sorted(levels, reverse=reverse):
            if all(abs(level - x) / x > 0.003 for x in out):
                out.append(level)
        return [round(x, 2) for x in out[:count]]

    return {"resistance": cluster(res, reverse=False), "support": cluster(sup, reverse=True)}


def _trend_label(close: pd.Series, fast: int, slow: int) -> str:
    if len(close) < slow + 2:
        return "unknown"
    f, s = ema(close, fast), ema(close, slow)
    slope = (s.iloc[-1] - s.iloc[-4]) / s.iloc[-4] * 100 if s.iloc[-4] else 0
    if close.iloc[-1] > f.iloc[-1] > s.iloc[-1] and slope > 0:
        return "up"
    if close.iloc[-1] < f.iloc[-1] < s.iloc[-1] and slope < 0:
        return "down"
    return "sideways"


def intraday_block(frame: pd.DataFrame, now: datetime) -> Dict[str, Any]:
    # Only bars complete at `now`: no in-progress bar live, and no look-ahead in replays.
    frame = frame[frame.index + pd.Timedelta(minutes=5) <= calendar.as_ist(now)]
    if frame.empty:
        raise ValueError("No completed 5-minute bars yet")
    session_date, bars, is_today = setups.completed_session_bars(frame, now, 5)
    if bars.empty:
        raise ValueError("No completed 5-minute bars yet")
    close, volume = bars["Close"].astype(float), bars["Volume"].fillna(0).astype(float)
    price = float(close.iloc[-1])
    earlier = frame[frame.index.date < session_date]
    prev_day = earlier[earlier.index.date == earlier.index.date.max()] if not earlier.empty else earlier
    opening = bars[bars.index.time < setups._plus(calendar.DEFAULT_OPEN, 15)]
    vwap = float(session_vwap(bars).iloc[-1])
    all_close = frame[frame.index.date <= session_date]["Close"].astype(float)
    m15 = frame[frame.index.date <= session_date].resample("15min").agg(
        {"Open": "first", "High": "max", "Low": "min", "Close": "last", "Volume": "sum"}).dropna()
    or_high = float(opening["High"].max()) if len(opening) >= 3 else None
    or_low = float(opening["Low"].min()) if len(opening) >= 3 else None
    avg_bar_vol = float(volume.iloc[:-1].mean()) if len(volume) > 1 else 0.0
    out: Dict[str, Any] = {
        "session_date": session_date.isoformat(), "is_today": is_today,
        "as_of": bars.index[-1].strftime("%H:%M"), "last_bar_iso": bars.index[-1].isoformat(),
        "bars_today": len(bars),
        "price": _r(price), "day_open": _r(float(bars["Open"].iloc[0])),
        "day_high": _r(float(bars["High"].max())), "day_low": _r(float(bars["Low"].min())),
        "change_from_open_pct": _r((price / float(bars["Open"].iloc[0]) - 1) * 100),
        "vwap": _r(vwap), "price_vs_vwap_pct": _r((price / vwap - 1) * 100) if vwap else None,
        "opening_range_15m": {"high": _r(or_high), "low": _r(or_low),
                              "mid": _r((or_high + or_low) / 2) if or_high else None},
        "ema9_5m": _r(float(ema(all_close, 9).iloc[-1])), "ema20_5m": _r(float(ema(all_close, 20).iloc[-1])),
        "rsi14_5m": _r(last_rsi(all_close, 14), 1),
        "rsi14_15m": _r(last_rsi(m15["Close"].astype(float), 14), 1) if len(m15) > 15 else None,
        "trend_5m": _trend_label(all_close, 9, 20), "trend_15m": _trend_label(m15["Close"].astype(float), 9, 20),
        "atr14_5m": _r(float(atr(frame[frame.index.date <= session_date], 14).iloc[-1])),
        "last_bar_volume_x_avg": _r(float(volume.iloc[-1]) / avg_bar_vol) if avg_bar_vol else None,
        "volume_today_vs_prev_day_same_time": None,
        "candles": candle_patterns(bars),
        "swing_levels_5m": swing_levels(frame[frame.index.date <= session_date].tail(150), price),
        "last_8_candles_5m": [
            {"t": idx.strftime("%H:%M"), "o": _r(float(r.Open)), "h": _r(float(r.High)), "l": _r(float(r.Low)),
             "c": _r(float(r.Close)), "v": int(r.Volume or 0)}
            for idx, r in bars.tail(8).iterrows()],
    }
    if not prev_day.empty:
        ph, pl, pc = float(prev_day["High"].max()), float(prev_day["Low"].min()), float(prev_day["Close"].iloc[-1])
        pivot = (ph + pl + pc) / 3
        same_time = prev_day[prev_day.index.time <= bars.index[-1].time()]["Volume"].sum()
        out.update(prev_day={"high": _r(ph), "low": _r(pl), "close": _r(pc)},
                   gap_pct=_r((float(bars["Open"].iloc[0]) / pc - 1) * 100),
                   pivots={"P": _r(pivot), "R1": _r(2 * pivot - pl), "R2": _r(pivot + ph - pl),
                           "S1": _r(2 * pivot - ph), "S2": _r(pivot - (ph - pl))})
        if same_time:
            out["volume_today_vs_prev_day_same_time"] = _r(float(volume.sum()) / float(same_time))
    return out


def daily_block(symbol: str, session_date) -> Dict[str, Any]:
    """Daily structure up to the previous session (today's partial bar is dropped)."""
    frame = data_provider.daily_history(symbol, period="1y")
    frame = frame[[d.date() < session_date for d in frame.index]]
    close = frame["Close"].astype(float)
    if len(close) < 30:
        return {}
    last = float(close.iloc[-1])
    out = {"close_yesterday": _r(last), "rsi14_daily": _r(last_rsi(close, 14), 1),
           "atr14_daily": _r(float(atr(frame, 14).iloc[-1])),
           "high_52w": _r(float(frame["High"].max())), "low_52w": _r(float(frame["Low"].min())),
           "ret_5d_pct": _r((last / float(close.iloc[-6]) - 1) * 100) if len(close) > 6 else None,
           "ret_20d_pct": _r((last / float(close.iloc[-21]) - 1) * 100) if len(close) > 21 else None}
    for n in (20, 50, 200):
        if len(close) > n:
            out[f"ma{n}"] = _r(float(sma(close, n).iloc[-1]))
    mas = [out.get(f"ma{n}") for n in (20, 50, 200)]
    if all(mas):
        out["daily_structure"] = ("uptrend (price > MA20 > MA50 > MA200)" if last > mas[0] > mas[1] > mas[2] else
                                  "downtrend (price < MA20 < MA50 < MA200)" if last < mas[0] < mas[1] < mas[2] else
                                  "mixed")
    vol = frame["Volume"].astype(float)
    out["avg_daily_value_cr"] = _r(float((close * vol).iloc[-20:].mean()) / 1e7, 1)
    return out


def news_block(symbol: str, name: str) -> List[Dict[str, Any]]:
    from services.news_service import get_stock_news
    try:
        items = get_stock_news(symbol, name)
    except Exception:  # noqa: BLE001
        return []
    return [{"title": n.get("title", "")[:180], "published": n.get("published", ""), "tags": n.get("tags", [])}
            for n in items[:5]]


def build(symbol: str, now: datetime, scan_row: Optional[Dict[str, Any]] = None,
          frame: Optional[pd.DataFrame] = None) -> Dict[str, Any]:
    """The full dossier for one symbol; raises ValueError when there is no usable intraday data."""
    clean = universe.normalize_symbol(symbol)
    name = universe.company_name(clean)
    frame = frame if frame is not None else data_provider.intraday(clean, period="5d", interval="5m")
    dossier: Dict[str, Any] = {"symbol": clean, "name": name, "intraday": intraday_block(frame, now)}
    try:
        session_date = datetime.fromisoformat(dossier["intraday"]["session_date"]).date()
        dossier["daily"] = daily_block(clean, session_date)
    except Exception as exc:  # noqa: BLE001
        log.info("daily block failed for %s: %s", clean, type(exc).__name__)
        dossier["daily"] = {}
    dossier["news"] = news_block(clean, name)
    if scan_row:
        dossier["scanner"] = {k: scan_row.get(k) for k in ("signal", "state", "score", "volume_ratio", "reasons")}
    return dossier

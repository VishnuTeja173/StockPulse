"""MA20/50/200 convergence: what usually happens next, how confident to be, and when to exit.

Built from history, not opinion. `build_events` finds every MA20/50/200 convergence (spread <= 5%) in
the NSE universe over the last years and records what followed over 60 trading days (~3 months):
return after 20 and 60 days, the worst drop on the way, whether +10% came before -8%, and what
several exit rules would have returned.

What the study found (3,210 events, Dec 2021 - Dec 2026):
- A convergence alone is close to a coin flip: 52.5% were higher after 3 months (median +1%), and the
  typical worst drop along the way was -7.7%.
- A short checklist separates better and worse setups in both halves of the period (2022-mid 2024 and
  mid 2024-2026): 50-day MA rising, 200-day MA rising, price within 10% of its 52-week high (each +1);
  more than 25% below the 52-week high, RSI under 45, MAs squeezed within 2% (each -1).
- The level moves with the market (good years lift every bucket), so the confidence shown is the
  success rate of the stock's checklist score over the most recent two years.
- A fitted model (nearest neighbours, logistic regression) did not beat the plain average out of
  sample, so it is not used.
- Exit: a daily close more than 1% below the 50-day MA kept losses smallest (worst 5% of trades -7.3%
  instead of -20.8% for holding 3 months) with a similar or better average in the recent period.
"""
import logging
from datetime import date, datetime, timedelta
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List, Optional

import numpy as np
import pandas as pd

from app.market import universe

log = logging.getLogger("stockpulse.screener.convergence")

EVENTS_FILE = Path(__file__).resolve().parents[3] / "data" / "ma_events" / "nse_ma_convergence_events.csv"
RECENT_DAYS = 730
MIN_BUCKET = 40
EXIT_BUFFER = 0.01  # exit on a close more than 1% below the 50-day MA


# ---------------------------------------------------------------- features

def _rsi(close: pd.Series, n: int = 14) -> pd.Series:
    d = close.diff()
    up = d.clip(lower=0).ewm(alpha=1 / n, adjust=False).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False).mean()
    return 100 - 100 / (1 + up / dn.replace(0, np.nan))


def features(close: pd.Series) -> Optional[Dict[str, Any]]:
    """Setup features at the last close (needs about 220 daily closes)."""
    close = close.dropna().astype(float)
    if len(close) < 221:
        return None
    m20, m50, m200 = (close.rolling(n).mean() for n in (20, 50, 200))
    p = float(close.iloc[-1])
    mas = [float(m20.iloc[-1]), float(m50.iloc[-1]), float(m200.iloc[-1])]
    hi, lo = max(mas), min(mas)
    high52 = float(close.tail(252).max())
    return {
        "price": round(p, 2), "ma20": round(mas[0], 2), "ma50": round(mas[1], 2), "ma200": round(mas[2], 2),
        "spread": round((hi - lo) / lo * 100, 2),
        "vs_cluster_hi": round((p / hi - 1) * 100, 2), "vs_cluster_lo": round((p / lo - 1) * 100, 2),
        "ma200_slope": round((m200.iloc[-1] / m200.iloc[-21] - 1) * 100, 2),
        "ma50_slope": round((m50.iloc[-1] / m50.iloc[-11] - 1) * 100, 2),
        "ret20": round((p / float(close.iloc[-21]) - 1) * 100, 2),
        "rsi": round(float(_rsi(close).iloc[-1]), 1),
        "vol20": round(float(close.pct_change().tail(20).std() * 100), 2),
        "off_high": round((p / high52 - 1) * 100, 2), "high52": round(high52, 2),
        "as_of": close.index[-1].date().isoformat() if hasattr(close.index[-1], "date") else str(close.index[-1]),
    }


CHECKS = [
    ("ma50_rising", +1, lambda f: f["ma50_slope"] > 0, "50-day average is rising", "50-day average is falling"),
    ("ma200_rising", +1, lambda f: f["ma200_slope"] > 0, "200-day average is rising", "200-day average is falling"),
    ("near_high", +1, lambda f: f["off_high"] > -10, "within 10% of its 52-week high",
     "more than 10% below its 52-week high"),
    ("far_below_high", -1, lambda f: f["off_high"] < -25, "more than 25% below its 52-week high (a falling stock)",
     None),
    ("weak_rsi", -1, lambda f: f["rsi"] < 45, "RSI under 45: momentum is weak", None),
    ("squeezed", -1, lambda f: f["spread"] < 2, "averages squeezed within 2%: often a stalled stock", None),
]


def score(f: Dict[str, Any]) -> Dict[str, Any]:
    total, items = 0, []
    for key, points, test, good_text, bad_text in CHECKS:
        hit = bool(test(f))
        if hit:
            total += points
            items.append({"key": key, "ok": points > 0, "text": good_text})
        elif points > 0 and bad_text:
            items.append({"key": key, "ok": False, "text": bad_text})
    return {"score": total, "checklist": items}


def _bucket(s: int) -> str:
    return "<=-1" if s <= -1 else "0" if s == 0 else "1" if s == 1 else "2" if s == 2 else "3+"


# ---------------------------------------------------------------- history

def _event_score(frame: pd.DataFrame) -> pd.Series:
    return ((frame.ma50_slope > 0).astype(int) + (frame.ma200_slope > 0).astype(int) + (frame.off_high > -10).astype(int)
            - (frame.off_high < -25).astype(int) - (frame.rsi < 45).astype(int) - (frame.spread < 2).astype(int))


@lru_cache(maxsize=2)
def _events(mtime: float) -> pd.DataFrame:
    frame = pd.read_csv(EVENTS_FILE)
    frame["score"] = _event_score(frame)
    frame["bucket"] = frame["score"].map(_bucket)
    return frame


def events() -> pd.DataFrame:
    if not EVENTS_FILE.exists():
        return pd.DataFrame()
    return _events(EVENTS_FILE.stat().st_mtime)


def _stats(rows: pd.DataFrame) -> Dict[str, Any]:
    rows = rows.dropna(subset=["ret60f"])
    if rows.empty:
        return {"n": 0}
    return {"n": int(len(rows)), "p_up_3m": round(float((rows.ret60f > 0).mean() * 100), 1),
            "p_up_1m": round(float((rows.ret20f > 0).mean() * 100), 1),
            "p_10_before_8": round(float(rows.win10_8.astype(bool).mean() * 100), 1),
            "median_3m": round(float(rows.ret60f.median()), 2),
            "p25_3m": round(float(rows.ret60f.quantile(0.25)), 2), "p75_3m": round(float(rows.ret60f.quantile(0.75)), 2),
            "median_worst_drop": round(float(rows.mdd60.median()), 2),
            "avg_hold_3m": round(float(rows.ret60f.mean()), 2), "avg_ma50_exit": round(float(rows.x_ma50.mean()), 2),
            "worst5_hold": round(float(rows.ret60f.quantile(0.05)), 2),
            "worst5_ma50_exit": round(float(rows.x_ma50.quantile(0.05)), 2),
            "from": str(rows.date.min()), "to": str(rows.date.max())}


def odds(s: int, today: Optional[date] = None) -> Dict[str, Any]:
    frame = events()
    if frame.empty:
        return {"n": 0, "window": "none"}
    today = today or date.today()
    known = frame.dropna(subset=["ret60f"])
    recent = known[known.date >= (today - timedelta(days=RECENT_DAYS)).isoformat()]
    rows = recent[recent.bucket == _bucket(s)]
    window = "last 2 years"
    if len(rows) < MIN_BUCKET:
        rows, window = known[known.bucket == _bucket(s)], "all years"
    return {**_stats(rows), "window": window, "bucket": _bucket(s), "all_recent": _stats(recent)}


def study() -> Dict[str, Any]:
    """The evidence behind the scores: outcomes by checklist score, early half vs recent half."""
    frame = events().dropna(subset=["ret60f"]) if not events().empty else pd.DataFrame()
    if frame.empty:
        return {"events": 0}
    mid = frame.date.sort_values().iloc[len(frame) // 2]
    out = []
    for b in ("<=-1", "0", "1", "2", "3+"):
        out.append({"bucket": b, "early": _stats(frame[(frame.bucket == b) & (frame.date < mid)]),
                    "recent": _stats(frame[(frame.bucket == b) & (frame.date >= mid)])})
    return {"events": int(len(frame)), "from": str(frame.date.min()), "to": str(frame.date.max()), "split": str(mid),
            "overall": _stats(frame), "by_score": out,
            "exit_rule": "Sell on a daily close more than 1% below the 50-day moving average."}


# ---------------------------------------------------------------- the read for one stock

def _verdict(s: int, f: Dict[str, Any], o: Dict[str, Any]) -> Dict[str, str]:
    p = o.get("p_up_3m")
    if f["price"] < f["ma50"] * (1 - EXIT_BUFFER):
        return {"verdict": "WAIT", "text": "Price is below its 50-day average: the exit rule would already be out. "
                                           "Wait for a close back above it."}
    if s >= 2 and p is not None and p >= 50:
        return {"verdict": "CONSIDER", "text": "One of the better convergence setups. Still close to even odds, so "
                                               "size it small and use the exit rule."}
    if s <= 0 or (p is not None and p < 45):
        return {"verdict": "AVOID", "text": "Setups like this were more often lower than higher 3 months later."}
    return {"verdict": "WATCH", "text": "Average setup. Wait for the 50-day average to turn up or the price to get "
                                        "closer to its 52-week high."}


def analyze(close: pd.Series, today: Optional[date] = None) -> Optional[Dict[str, Any]]:
    f = features(close)
    if f is None:
        return None
    sc = score(f)
    o = odds(sc["score"], today)
    v = _verdict(sc["score"], f, o)
    exit_level = round(f["ma50"] * (1 - EXIT_BUFFER), 2)
    return {"features": f, **sc, "odds": o, **v, "confidence": o.get("p_up_3m"),
            "plan": {"exit_below": exit_level, "exit_rule": "Sell on a daily close below this (1% under the 50-day "
                     "average). It moves up as the average rises.",
                     "risk_to_exit_pct": round((exit_level / f["price"] - 1) * 100, 2),
                     "expect_drop_pct": o.get("median_worst_drop"),
                     "note": "Half of past setups fell at least this much at some point in the 3 months, even "
                             "the ones that ended higher."}}


def position_check(symbol: str, buy_price: float, buy_date: Optional[str] = None,
                   close: Optional[pd.Series] = None) -> Dict[str, Any]:
    """Hold or exit for a stock you own, by the exit rule the study supports."""
    from app.market.data_provider import daily_history
    clean = universe.normalize_symbol(symbol)
    if close is None:
        close = daily_history(clean, period="2y")["Close"]
    a = analyze(close)
    if a is None:
        raise ValueError(f"Not enough price history for {clean}")
    f = a["features"]
    price, ma20, ma50 = f["price"], f["ma20"], f["ma50"]
    exit_level = a["plan"]["exit_below"]
    since = close
    if buy_date:
        try:
            since = close[close.index >= pd.Timestamp(datetime.fromisoformat(buy_date))]
        except ValueError:
            since = close
    peak = float(since.max()) if len(since) else price
    pnl_pct = round((price / buy_price - 1) * 100, 2)
    if price < exit_level:
        action, why = "EXIT", (f"The last close ₹{price} is below the exit level ₹{exit_level} (1% under the 50-day "
                               f"average ₹{ma50}). The rule says sell; in the study, waiting past this point more "
                               "often deepened the loss.")
    elif price < ma50 * 1.02 or (price < ma20 and f["ma50_slope"] <= 0):
        action, why = "CAUTION", (f"Close to the exit level: ₹{price} vs exit below ₹{exit_level}. Hold only while "
                                  "it closes above that; decide at the close, not during the day.")
    else:
        action, why = "HOLD", (f"Above its 50-day average (₹{ma50}). Keep holding while daily closes stay above "
                               f"₹{exit_level}.")
    return {"symbol": clean, "name": universe.company_name(clean), "buy_price": buy_price, "buy_date": buy_date,
            "price": price, "pnl_pct": pnl_pct, "peak_since_buy": round(peak, 2),
            "off_peak_pct": round((price / peak - 1) * 100, 2) if peak else None,
            "action": action, "why": why, "exit_below": exit_level,
            "loss_at_exit_pct": round((exit_level / buy_price - 1) * 100, 2),
            "analysis": a}


# ---------------------------------------------------------------- building the history

def build_events(symbols: List[str], period: str = "6y") -> pd.DataFrame:
    import yfinance as yf

    from app.market.data_provider import batch_daily_closes
    panel = batch_daily_closes(symbols, period=period)
    panel = panel["Close"] if "Close" in panel.columns else panel
    nifty = yf.download("^NSEI", period=period, interval="1d", progress=False, auto_adjust=True)["Close"].squeeze()
    nifty.index = nifty.index.tz_localize(None) if nifty.index.tz is not None else nifty.index
    n200 = nifty.rolling(200).mean()
    rows = []
    for col in panel.columns:
        c = panel[col].dropna()
        if len(c) < 320:
            continue
        m20, m50, m200 = (c.rolling(n).mean() for n in (20, 50, 200))
        hi = pd.concat([m20, m50, m200], axis=1).max(axis=1)
        lo = pd.concat([m20, m50, m200], axis=1).min(axis=1)
        spread = (hi - lo) / lo
        conv = spread <= 0.05
        r = _rsi(c)
        vol = c.pct_change().rolling(20).std()
        high252 = c.rolling(252).max()
        vals, last_event = c.values, -999
        for i in range(260, len(c)):
            if not conv.iloc[i] or i - last_event < 20:
                continue
            if conv.iloc[i - 10:i].any() and i - last_event < 60:  # still the same episode
                continue
            last_event = i
            p, fwd, day = vals[i], vals[i + 1:i + 61], c.index[i]
            nd = min(nifty.index.searchsorted(day), len(nifty) - 1)
            row = {"symbol": str(col).replace(".NS", ""), "date": day.date().isoformat(), "price": round(float(p), 2),
                   "spread": spread.iloc[i] * 100, "vs_cluster_hi": (p / hi.iloc[i] - 1) * 100,
                   "vs_cluster_lo": (p / lo.iloc[i] - 1) * 100,
                   "ma200_slope": (m200.iloc[i] / m200.iloc[i - 20] - 1) * 100,
                   "ma50_slope": (m50.iloc[i] / m50.iloc[i - 10] - 1) * 100,
                   "ret20": (p / vals[i - 20] - 1) * 100, "rsi": r.iloc[i], "vol20": vol.iloc[i] * 100,
                   "off_high": (p / high252.iloc[i] - 1) * 100,
                   "nifty_up": bool(nifty.iloc[nd] > n200.iloc[nd]) if pd.notna(n200.iloc[nd]) else None}
            if len(fwd) >= 60:
                up = np.argmax(fwd >= p * 1.10) if (fwd >= p * 1.10).any() else 999
                dn = np.argmax(fwd <= p * 0.92) if (fwd <= p * 0.92).any() else 999
                m50f = m50.values[i + 1:i + 61]
                k = np.argmax(fwd < m50f * (1 - EXIT_BUFFER)) if (fwd < m50f * (1 - EXIT_BUFFER)).any() else None
                row.update(ret20f=(fwd[19] / p - 1) * 100, ret60f=(fwd[59] / p - 1) * 100,
                           mdd60=(fwd.min() / p - 1) * 100, mfe60=(fwd.max() / p - 1) * 100, win10_8=bool(up < dn),
                           x_ma50=(fwd[k] / p - 1) * 100 if k is not None else (fwd[59] / p - 1) * 100,
                           ma50_exit_day=int(k + 1) if k is not None else None)
            rows.append(row)
    frame = pd.DataFrame(rows)
    num = frame.select_dtypes("number").columns
    frame[num] = frame[num].round(3)
    return frame


def save(frame: pd.DataFrame) -> Path:
    EVENTS_FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = EVENTS_FILE.with_suffix(".tmp")
    frame.to_csv(tmp, index=False)
    tmp.replace(EVENTS_FILE)
    return EVENTS_FILE

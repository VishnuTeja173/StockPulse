"""Lessons the agent learns from its own trades, and the rules they enforce.

How the agent learns:
1. Every idea stores its entry context: the market (NIFTY against its VWAP, its 30-minute move), the
   time, the stock's gap, how far it is above VWAP, its stop distance, trends and RSI.
2. Every lesson is a condition on that context ("NIFTY is below its VWAP") with a record: how trades
   taken while the condition held have done, against trades taken without it.
3. A lesson is ACTIVE (enforced) when trades under its condition lose (average <= -0.05R over at
   least 8 trades) and do clearly worse than the rest. It is WATCHING otherwise.
4. Ideas that break an active lesson are not sent. They are still tracked silently as "shadow" ideas,
   so the record keeps growing: if blocked trades start to win, the lesson is relaxed again.
5. After the close every losing trade gets a post-mortem naming what went wrong, and the lessons
   are recomputed from the last 60 days of real and shadow trades.

Lessons start from a prior: a 60-day replay of the agent's rules on real NSE 5-minute bars
(11 Sep - 10 Dec 2026, 452 trades, no look-ahead). The prior counts as at most PRIOR_WEIGHT trades,
so the agent's own live results take over as they accumulate.
"""
import logging
from dataclasses import dataclass, field
from datetime import datetime, time, timedelta
from typing import Any, Callable, Dict, List, Optional

import pandas as pd
from sqlalchemy.orm import Session

import models
from app.core.timeutil import utcnow
from app.market import calendar, data_provider

log = logging.getLogger("stockpulse.agent.lessons")

WINDOW_DAYS = 60
PRIOR_WEIGHT = 40          # the replay prior counts as at most this many trades
MIN_TRADES = 8
ACTIVATE_AVG_R = -0.05     # trades under the condition lose on average...
MIN_GAP_R = 0.10           # ...and do at least this much worse than trades without it
MAX_LOSSES_PER_DAY = 3     # stop sending new ideas after this many losing trades in a day
MAX_NEW_PER_REVIEW = 2


# ---------------------------------------------------------------- market context

def market_context(now: datetime, frame: Optional[pd.DataFrame] = None) -> Optional[Dict[str, Any]]:
    """NIFTY 50 right now from completed 5-minute bars. VWAP is price-based (Yahoo has no index volume)."""
    now = calendar.as_ist(now)
    try:
        frame = frame if frame is not None else data_provider.index_intraday("^NSEI", "5d", "5m")
    except Exception as exc:  # noqa: BLE001
        log.info("NIFTY bars unavailable: %s", exc)
        return None
    bars = frame[(frame.index.date == now.date()) & (frame.index + pd.Timedelta(minutes=5) <= now)]
    if len(bars) < 3:
        return None
    close = bars["Close"].astype(float)
    typical = (bars["High"] + bars["Low"] + bars["Close"]).astype(float) / 3
    vwap = float(typical.expanding().mean().iloc[-1])
    last = float(close.iloc[-1])
    opening = bars[bars.index.time < time(9, 30)]
    or_high, or_low = float(opening["High"].max()), float(opening["Low"].min())
    back = float(close.iloc[max(0, len(close) - 7)])
    return {"as_of": bars.index[-1].strftime("%H:%M"), "price": round(last, 2), "vwap": round(vwap, 2),
            "above_vwap": last > vwap, "vs_vwap_pct": round((last / vwap - 1) * 100, 2),
            "slope_30m_pct": round((last / back - 1) * 100, 2),
            "change_from_open_pct": round((last / float(bars["Open"].iloc[0]) - 1) * 100, 2),
            "off_high_pct": round((last / float(bars["High"].max()) - 1) * 100, 2),
            "opening_range": {"high": round(or_high, 2), "low": round(or_low, 2)}}


def entry_context(dossier: Dict[str, Any], market: Optional[Dict[str, Any]], now: datetime,
                  entry: float, stop: float) -> Dict[str, Any]:
    intra = dossier["intraday"]
    return {
        "time": calendar.as_ist(now).strftime("%H:%M"),
        "market_above_vwap": market["above_vwap"] if market else None,
        "market_slope_30m_pct": market["slope_30m_pct"] if market else None,
        "market_change_pct": market["change_from_open_pct"] if market else None,
        "gap_pct": intra.get("gap_pct"), "vs_vwap_pct": intra.get("price_vs_vwap_pct"),
        "risk_pct": round((entry - stop) / entry * 100, 2) if entry else None,
        "trend_5m": intra.get("trend_5m"), "trend_15m": intra.get("trend_15m"),
        "rsi14_15m": intra.get("rsi14_15m"), "volume_x": intra.get("last_bar_volume_x_avg"),
    }


# ---------------------------------------------------------------- the lessons

def _num(ctx, key):
    value = ctx.get(key)
    return float(value) if isinstance(value, (int, float)) else None


@dataclass(frozen=True)
class Lesson:
    key: str
    title: str
    why: str
    rule: str
    applies: Callable[[Dict[str, Any]], bool]   # True when the context breaks the lesson
    prior: Dict[str, float] = field(default_factory=dict)  # replay: n/avg_r/win for broken, avg_r for the rest
    market_wide: bool = False                     # applies to the whole desk (market or clock), not one stock


LESSONS: List[Lesson] = [
    Lesson("market_below_vwap", "Don't buy while NIFTY is below its VWAP",
           "Breakouts need the market behind them. With NIFTY under its average price for the day, "
           "sellers are in control and most stock breakouts fail. This is what sank all 8 ideas on 10 Dec 2026.",
           "No new long while NIFTY trades below its VWAP.",
           lambda c: c.get("market_above_vwap") is False,
           {"n": 193, "avg_r": -0.074, "win": 36.3, "rest_avg_r": 0.052}, market_wide=True),
    Lesson("market_falling", "Don't buy while NIFTY is falling",
           "A stock rarely holds a breakout while the index is sliding. Entries made while NIFTY was lower "
           "than 30 minutes earlier lost on average.",
           "No new long while NIFTY is lower than 30 minutes ago.",
           lambda c: (_num(c, "market_slope_30m_pct") or 0) < 0 if c.get("market_slope_30m_pct") is not None else False,
           {"n": 198, "avg_r": -0.102, "win": 36.9, "rest_avg_r": 0.077}, market_wide=True),
    Lesson("late_entry", "No new trades after 13:00",
           "Late breakouts have little time left to reach the target before the 15:15 exit and often fade "
           "in the afternoon.",
           "No new entries after 13:00.",
           lambda c: (c.get("time") or "00:00") >= "13:00",
           {"n": 23, "avg_r": -0.307, "win": 21.7, "rest_avg_r": 0.015}, market_wide=True),
    Lesson("gap_up_chase", "Don't chase stocks that gapped up more than 1%",
           "After a big gap the easy move is already done; gap-ups often fill back toward the previous close.",
           "Skip stocks that opened more than 1% above yesterday's close.",
           lambda c: (_num(c, "gap_pct") or 0) > 1.0,
           {"n": 48, "avg_r": -0.233, "win": 31.2, "rest_avg_r": 0.026}),
    Lesson("counter_trend", "Don't buy against a falling 15-minute trend",
           "A pop inside a 15-minute downtrend is usually a bounce for sellers, not a new move up.",
           "Skip stocks whose 15-minute trend is down.",
           lambda c: c.get("trend_15m") == "down",
           {"n": 8, "avg_r": -0.246, "win": 37.5, "rest_avg_r": 0.003}),
    Lesson("extended_vwap", "Don't chase a stock far above its VWAP",
           "Buying more than 1.5% above VWAP means a wide gap to the natural support; pullbacks hit the stop.",
           "Skip stocks more than 1.5% above their VWAP (wait for a pullback).",
           lambda c: (_num(c, "vs_vwap_pct") or 0) > 1.5,
           {"n": 36, "avg_r": -0.061, "win": 30.6, "rest_avg_r": 0.003}),
    Lesson("tight_stop", "Don't use a stop tighter than 0.5%",
           "Very tight stops sit inside normal 5-minute noise and get hit before the move starts.",
           "Skip plans whose stop is less than 0.5% below the entry.",
           lambda c: (_num(c, "risk_pct") or 1) < 0.5,
           {"n": 53, "avg_r": -0.060, "win": 35.8, "rest_avg_r": 0.006}),
]
BY_KEY = {lesson.key: lesson for lesson in LESSONS}


def _combine(prior: Dict[str, float], live: Dict[str, Any], key: str = "avg_r", n_key: str = "n"):
    pn = min(prior.get(n_key, 0), PRIOR_WEIGHT)
    ln = live.get(n_key, 0)
    if pn + ln == 0:
        return 0, None
    pv = prior.get(key) or 0.0
    lv = live.get(key) or 0.0
    return pn + ln, round((pn * pv + ln * lv) / (pn + ln), 3)


def _status(stats: Dict[str, Any]) -> str:
    n, avg = stats["combined"]["n"], stats["combined"]["avg_r"]
    rest = stats["combined"]["rest_avg_r"]
    if n >= MIN_TRADES and avg is not None and avg <= ACTIVATE_AVG_R and (rest is None or avg <= rest - MIN_GAP_R):
        return "ACTIVE"
    if stats["live"]["n"] >= MIN_TRADES * 2 and avg is not None and avg > 0:
        return "RETIRED"   # broken-lesson trades now make money: the lesson was wrong or the market changed
    return "WATCHING"


def _stats(rows: List[Dict[str, Any]]) -> Dict[str, Any]:
    if not rows:
        return {"n": 0, "avg_r": None, "win": None, "total_r": 0.0}
    rs = [r["r"] for r in rows]
    return {"n": len(rs), "avg_r": round(sum(rs) / len(rs), 3), "win": round(sum(1 for r in rs if r > 0) / len(rs) * 100, 1),
            "total_r": round(sum(rs), 2)}


def evaluate(trades: List[Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
    """Pure: trades [{context, r, shadow}] -> per-lesson stats and status."""
    out = {}
    for lesson in LESSONS:
        broken = [t for t in trades if lesson.applies(t["context"])]
        kept = [t for t in trades if not lesson.applies(t["context"])]
        live, rest = _stats(broken), _stats(kept)
        n, avg = _combine(lesson.prior, live)
        _, rest_avg = _combine({"n": lesson.prior.get("n", 0), "avg_r": lesson.prior.get("rest_avg_r")},
                               {"n": rest["n"], "avg_r": rest["avg_r"]})
        stats = {"prior": lesson.prior, "live": live, "live_rest": rest,
                 "combined": {"n": n, "avg_r": avg, "rest_avg_r": rest_avg},
                 "blocked_shadow": _stats([t for t in broken if t.get("shadow")])}
        out[lesson.key] = {"status": _status(stats), "stats": stats}
    return out


def active_keys(statuses: Dict[str, str]) -> List[str]:
    return [k for k, s in statuses.items() if s == "ACTIVE"]


def violations(context: Dict[str, Any], statuses: Dict[str, str], market_only: bool = False) -> List[Dict[str, str]]:
    out = []
    for lesson in LESSONS:
        if statuses.get(lesson.key) != "ACTIVE" or (market_only and not lesson.market_wide):
            continue
        if lesson.applies(context):
            out.append({"key": lesson.key, "title": lesson.title, "rule": lesson.rule})
    return out


def default_statuses() -> Dict[str, str]:
    return {k: v["status"] for k, v in evaluate([]).items()}


# ---------------------------------------------------------------- persistence

def _trades(db: Session, since: str) -> List[Dict[str, Any]]:
    rows = db.query(models.TradeIdea).filter(models.TradeIdea.session_date >= since,
                                             models.TradeIdea.result_r.isnot(None)).all()
    return [{"context": (r.evidence or {}).get("context") or {}, "r": r.result_r, "shadow": bool(r.shadow)}
            for r in rows if (r.evidence or {}).get("context")]


def ensure(db: Session) -> List[models.AgentLesson]:
    rows = {r.key: r for r in db.query(models.AgentLesson).all()}
    if len(rows) < len(LESSONS):
        base = evaluate([])
        for lesson in LESSONS:
            if lesson.key not in rows:
                row = models.AgentLesson(key=lesson.key, status=base[lesson.key]["status"],
                                         stats=base[lesson.key]["stats"],
                                         activated_at=utcnow() if base[lesson.key]["status"] == "ACTIVE" else None,
                                         note="Learned from the 60-day replay of the agent's own rules.")
                db.add(row)
                rows[lesson.key] = row
        db.commit()
    return [rows[lesson.key] for lesson in LESSONS]


def statuses(db: Session) -> Dict[str, str]:
    return {r.key: r.status for r in ensure(db)}


def refresh(db: Session, now: Optional[datetime] = None) -> List[Dict[str, Any]]:
    """Recompute every lesson from the last WINDOW_DAYS of real and shadow trades. Returns status changes."""
    now = calendar.as_ist(now or calendar.now_ist())
    since = (now - timedelta(days=WINDOW_DAYS)).date().isoformat()
    result = evaluate(_trades(db, since))
    changes = []
    for row in ensure(db):
        new = result[row.key]
        if new["status"] != row.status:
            changes.append({"key": row.key, "title": BY_KEY[row.key].title, "from": row.status, "to": new["status"]})
            row.note = (f"{row.status} -> {new['status']} on {now.date().isoformat()}: trades breaking it now average "
                        f"{new['stats']['combined']['avg_r']}R over {new['stats']['combined']['n']} (incl. prior).")
            if new["status"] == "ACTIVE":
                row.activated_at = utcnow()
        row.status, row.stats, row.updated_at = new["status"], new["stats"], utcnow()
    db.commit()
    return changes


def note_block(db: Session, key: str) -> None:
    row = db.query(models.AgentLesson).filter_by(key=key).first()
    if row is not None:
        row.times_applied = (row.times_applied or 0) + 1


def lesson_dict(row: models.AgentLesson) -> Dict[str, Any]:
    from app.core.timeutil import to_iso_utc
    lesson = BY_KEY.get(row.key)
    return {"key": row.key, "title": lesson.title if lesson else row.key, "why": lesson.why if lesson else "",
            "rule": lesson.rule if lesson else "", "market_wide": bool(lesson and lesson.market_wide),
            "status": row.status, "stats": row.stats or {}, "times_applied": row.times_applied or 0,
            "note": row.note, "activated_at": to_iso_utc(row.activated_at), "updated_at": to_iso_utc(row.updated_at)}


def for_prompt(db: Session) -> List[str]:
    out = []
    for row in ensure(db):
        lesson = BY_KEY[row.key]
        c = (row.stats or {}).get("combined", {})
        tag = "ENFORCED" if row.status == "ACTIVE" else "watch"
        out.append(f"[{tag}] {lesson.title}: {lesson.rule} (trades breaking it: {c.get('n')} at {c.get('avg_r')}R "
                   f"average vs {c.get('rest_avg_r')}R otherwise)")
    return out


# ---------------------------------------------------------------- post-mortem

def post_mortem(idea: models.TradeIdea, market_at_exit: Optional[Dict[str, Any]]) -> List[str]:
    """Plain-English reasons a trade lost, from its entry context and what happened after."""
    ctx = (idea.evidence or {}).get("context") or {}
    reasons = [f"Broke the lesson \"{BY_KEY[k].title}\"." for k in BY_KEY if BY_KEY[k].applies(ctx)]
    risk = idea.entry - idea.stop
    if risk > 0 and idea.high_since_entry is not None:
        best = (idea.high_since_entry - idea.entry) / risk
        if best < 0.3:
            reasons.append(f"No follow-through: the best move after entry was only {best:.1f}R, so the breakout "
                           "failed straight away.")
        elif idea.status == "BREAKEVEN" or best >= 0.8:
            reasons.append(f"It went {best:.1f}R in our favour first, then reversed.")
    entry_mkt = ctx.get("market_change_pct")
    if market_at_exit and entry_mkt is not None:
        moved = market_at_exit["change_from_open_pct"] - entry_mkt
        if moved <= -0.15:
            reasons.append(f"The market turned against it: NIFTY fell {abs(moved):.2f}% while the trade was open.")
    if not reasons:
        reasons.append("No rule was broken: this was a normal losing trade within the plan's risk.")
    return reasons

"""IPO outlook: odds from comparable past NSE IPOs, plus the written verdict.

For every IPO that is open or upcoming (stage APPLY) and every IPO listing today (stage LISTING):
1. Live subscription by category comes straight from NSE's issue page.
2. The nearest past IPOs in data/ipo_history (same segment; similar total and QIB subscription,
   issue size and market mood) give the odds: share that opened above the issue price, share that
   opened 10%+ higher, median and spread of the listing gain, median day-5 result.
3. Claude (or, without it, fixed rules) turns that into a verdict, a confidence and a plan.
Outlooks are stored per day; once an IPO lists, the actual listing gain is filled in so the track
record shows how the verdicts did.
"""
import logging
import math
from datetime import date, datetime
from functools import lru_cache
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
from sqlalchemy.orm import Session

import models
from app.ai import claude_client
from app.core.timeutil import to_iso_utc
from app.domains.ipo import history
from app.market import calendar
from models_ipo import IpoCompany

log = logging.getLogger("stockpulse.ipo.outlook")
K = 25
MIN_COMPARABLES = 8


# ---------------------------------------------------------------- comparables

def _features(segment: str, sub_total: Optional[float], sub_qib: Optional[float], size_cr: Optional[float],
              nifty_20d: Optional[float]) -> Dict[str, Optional[float]]:
    def lg(x):
        return math.log1p(x) if x is not None and x >= 0 else None
    return {"segment": segment, "sub": lg(sub_total), "qib": lg(sub_qib), "size": lg(size_cr),
            "mood": nifty_20d / 5 if nifty_20d is not None else None}


def comparables(frame: pd.DataFrame, segment: str, sub_total: Optional[float], sub_qib: Optional[float],
                size_cr: Optional[float], nifty_20d: Optional[float], k: int = K,
                exclude: Optional[str] = None) -> pd.DataFrame:
    """The k nearest past IPOs (same segment, with a listing result), nearest first."""
    pool = frame[(frame.segment == segment) & frame.listing_gain_pct.notna()]
    if exclude:
        pool = pool[pool.symbol != exclude]
    if pool.empty:
        return pool
    f = _features(segment, sub_total, sub_qib, size_cr, nifty_20d)
    if f["sub"] is None:
        return pool.iloc[0:0]  # without demand data there is no fair comparison
    pool = pool[pool.sub_total.notna()]
    dist = (np.log1p(pool.sub_total.astype(float)) - f["sub"]) ** 2 * 1.0
    if f["qib"] is not None and segment == "Mainboard":
        qib = np.log1p(pool.sub_qib.astype(float).fillna(pool.sub_total.astype(float)))
        dist = dist + (qib - f["qib"]) ** 2 * 1.5
    if f["size"] is not None:
        size = np.log1p(pool.offered_cr.astype(float)).fillna(f["size"])
        dist = dist + (size - f["size"]) ** 2 * 0.3
    if f["mood"] is not None:
        mood = (pool.nifty_20d_pct.astype(float) / 5).fillna(f["mood"])
        dist = dist + (mood - f["mood"]) ** 2 * 0.2
    return pool.assign(distance=np.sqrt(dist)).sort_values("distance").head(k)


def odds(comps: pd.DataFrame) -> Dict[str, Any]:
    if comps.empty:
        return {"n": 0}
    gain = comps.listing_gain_pct.astype(float)
    day5 = comps.day5_close_pct.dropna().astype(float)
    return {"n": int(len(comps)), "prob_listing_gain": round(float((gain > 0).mean()) * 100, 1),
            "prob_gain_10": round(float((gain >= 10).mean()) * 100, 1),
            "median_gain_pct": round(float(gain.median()), 2),
            "p25_gain_pct": round(float(gain.quantile(0.25)), 2), "p75_gain_pct": round(float(gain.quantile(0.75)), 2),
            "worst_pct": round(float(gain.min()), 2),
            "median_day5_pct": round(float(day5.median()), 2) if len(day5) else None,
            "day5_better_than_open_pct": round(float((comps.day5_close_pct > comps.listing_gain_pct).mean()) * 100, 1)
            if len(day5) else None,
            "examples": [{"company": r.company, "listing_date": str(r.listing_date), "sub_total": r.sub_total,
                          "sub_qib": None if pd.isna(r.sub_qib) else r.sub_qib,
                          "listing_gain_pct": r.listing_gain_pct,
                          "day5_close_pct": None if pd.isna(r.day5_close_pct) else r.day5_close_pct}
                         for r in comps.head(6).itertuples()]}


def base_rate(frame: pd.DataFrame, segment: str) -> Dict[str, Any]:
    pool = frame[(frame.segment == segment) & frame.listing_gain_pct.notna()]
    if pool.empty:
        return {"n": 0}
    return {"n": int(len(pool)), "prob_listing_gain": round(float((pool.listing_gain_pct > 0).mean()) * 100, 1),
            "median_gain_pct": round(float(pool.listing_gain_pct.median()), 2)}


@lru_cache(maxsize=4)
def _calibration(mtime: float) -> Dict[str, Any]:
    """Leave-one-out check: how well 'comparable odds' predicted actual listings in the history."""
    frame = history.load()
    rows = frame[frame.listing_gain_pct.notna() & frame.sub_total.notna()]
    preds, actual = [], []
    for r in rows.itertuples():
        comps = comparables(frame, r.segment, r.sub_total, None if pd.isna(r.sub_qib) else r.sub_qib,
                            None if pd.isna(r.offered_cr) else r.offered_cr,
                            None if pd.isna(r.nifty_20d_pct) else r.nifty_20d_pct, exclude=r.symbol)
        if len(comps) < MIN_COMPARABLES:
            continue
        preds.append(float((comps.listing_gain_pct > 0).mean()))
        actual.append(1.0 if r.listing_gain_pct > 0 else 0.0)
    if not preds:
        return {"n": 0}
    p, a = np.array(preds), np.array(actual)
    buckets = []
    for lo, hi in ((0, 0.4), (0.4, 0.6), (0.6, 0.8), (0.8, 1.01)):
        mask = (p >= lo) & (p < hi)
        if mask.sum():
            buckets.append({"predicted": f"{int(lo * 100)}-{min(100, int(hi * 100))}%", "ipos": int(mask.sum()),
                            "actually_listed_higher_pct": round(float(a[mask].mean()) * 100, 1)})
    base = float(a.mean())
    return {"n": len(p), "brier": round(float(((p - a) ** 2).mean()), 3),
            "brier_base_rate": round(float(((base - a) ** 2).mean()), 3),
            "accuracy_at_50": round(float(((p >= 0.5) == (a == 1)).mean()) * 100, 1), "buckets": buckets}


def calibration() -> Dict[str, Any]:
    mtime = history.HISTORY_FILE.stat().st_mtime if history.HISTORY_FILE.exists() else 0.0
    return _calibration(mtime)


# ---------------------------------------------------------------- the live inputs

def _bare(ticker: str) -> str:
    return (ticker or "").upper().replace(".NS", "").replace(".BO", "")


def live_subscription(symbol: str, segment: str, issue_price: Optional[float]) -> Dict[str, Optional[float]]:
    try:
        session = history.nse_session()
        return history.parse_subscription(history.issue_detail(session, symbol, segment), issue_price)
    except Exception as exc:  # noqa: BLE001
        log.info("live subscription failed for %s: %s", symbol, type(exc).__name__)
        return {}


def listing_today(day: date) -> List[Dict[str, Any]]:
    try:
        return history.past_issues(history.nse_session(), day, day)
    except Exception as exc:  # noqa: BLE001
        log.info("listing-today lookup failed: %s", type(exc).__name__)
        return []


def _nifty_20d_now() -> Optional[float]:
    try:
        import yfinance as yf
        closes = yf.Ticker("^NSEI").history(period="3mo", interval="1d")["Close"]
        return round((float(closes.iloc[-1]) / float(closes.iloc[-21]) - 1) * 100, 2)
    except Exception:  # noqa: BLE001
        return None


def active_ipos(db: Session, today: date) -> List[Tuple[IpoCompany, str]]:
    """(company, stage) for issues open or opening soon (APPLY) and those listing today (LISTING)."""
    from app.domains.ipo.service import company_phase
    out: List[Tuple[IpoCompany, str]] = []
    listing = {i["symbol"]: i for i in listing_today(today)}
    rows = db.query(IpoCompany).filter(IpoCompany.is_sample.is_(False)).all()
    for c in rows:
        symbol = _bare(c.ticker)
        if symbol in listing:
            out.append((c, "LISTING"))
            continue
        d = c.ipo_detail
        if not d or not d.ipo_open_date:
            continue
        if company_phase(c) in ("OPEN", "UPCOMING") and d.ipo_close_date and d.ipo_close_date >= today:
            out.append((c, "APPLY"))
    return out


# ---------------------------------------------------------------- verdicts

def _rules_verdict(stage: str, o: Dict[str, Any], has_sub: bool) -> Tuple[str, int, str]:
    if stage == "LISTING":
        if o.get("n", 0) < MIN_COMPARABLES:
            return "BOOK_ON_LISTING", 50, "Too few comparable IPOs; booking at the open is the safer default."
        better = o.get("day5_better_than_open_pct") or 0
        return (("HOLD_ON_LISTING", int(better), f"In {better:.0f}% of comparable IPOs the day-5 close beat the "
                 "listing price.") if better >= 55 else
                ("BOOK_ON_LISTING", int(100 - better), f"Only {better:.0f}% of comparable IPOs were higher on day 5 "
                 "than at the listing open."))
    if not has_sub or o.get("n", 0) < MIN_COMPARABLES:
        return "WAIT_FOR_DATA", 0, "Subscription data is not in yet; check again on the last bidding day."
    p, med = o["prob_listing_gain"], o["median_gain_pct"]
    if p >= 75 and med >= 15:
        return "APPLY", int(p), f"{p:.0f}% of comparable IPOs listed higher (median {med:+.1f}%)."
    if p >= 62:
        return "APPLY_FOR_LISTING_GAIN", int(p), f"{p:.0f}% of comparable IPOs listed higher (median {med:+.1f}%)."
    if p >= 45:
        return "NEUTRAL", int(p), f"Only {p:.0f}% of comparable IPOs listed higher (median {med:+.1f}%)."
    return "AVOID", int(p), f"Most comparable IPOs listed below or near the issue price ({p:.0f}% higher)."


def build_inputs(db: Session, today: date) -> List[Dict[str, Any]]:
    frame = history.load()
    mood = _nifty_20d_now()
    items = []
    for company, stage in active_ipos(db, today):
        d = company.ipo_detail
        symbol = _bare(company.ticker)
        price = (d.issue_price or d.price_band_high) if d else None
        sub = live_subscription(symbol, company.segment or "Mainboard", price)
        sub_total = sub.get("sub_total") or (d.subscription_total if d and d.subscription_total else None)
        if d and d.ipo_open_date and d.ipo_open_date > today:
            sub_total = None  # bidding has not started
        comps = comparables(frame, company.segment or "Mainboard", sub_total, sub.get("sub_qib"),
                            sub.get("offered_cr") or (d.issue_size_cr if d else None), mood)
        o = odds(comps)
        score = None
        if company.scores:  # newest first
            s = company.scores[0]
            score = {"final_research_score": s.final_research_score, "fundamental_quality": s.fundamental_quality_score,
                     "governance": s.governance_score, "valuation": s.valuation_score, "risk": s.risk_score,
                     "data_confidence": s.confidence_score, "warnings": (s.warnings or [])[:5]}
        items.append({
            "company_id": company.id, "company": company.company_name, "symbol": symbol, "stage": stage,
            "segment": company.segment, "sector": company.sector,
            "open_date": str(d.ipo_open_date) if d and d.ipo_open_date else None,
            "close_date": str(d.ipo_close_date) if d and d.ipo_close_date else None,
            "price_band": [d.price_band_low, d.price_band_high] if d else None, "lot_size": d.lot_size if d else None,
            "issue_size_cr": d.issue_size_cr if d else None, "offered_cr_bid_portion": sub.get("offered_cr"),
            "subscription": {"total": sub_total, "qib": sub.get("sub_qib"), "nii": sub.get("sub_nii"),
                             "retail": sub.get("sub_retail")},
            "fundamental_score": score, "nifty_20d_pct": mood,
            "comparable_odds": o, "segment_base_rate": base_rate(frame, company.segment or "Mainboard"),
        })
    return items


def run(db: Session, now: Optional[datetime] = None, use_ai: bool = True) -> Dict[str, Any]:
    """Compute and store today's outlooks; returns a summary."""
    import json
    from app.domains.agent.engine import _broadcast, _finish_run, _start_run, can_call_claude
    from app.domains.agent.prompts import IPO_SYSTEM, IpoBriefOut

    now = calendar.as_ist(now or calendar.now_ist())
    today = now.date()
    resolve_actuals(db)
    items = build_inputs(db, today)
    if not items:
        return {"skipped": "no open, upcoming or listing IPOs"}
    run_row = _start_run(db, "ipo", today.isoformat())
    run_row.candidates = len(items)
    views: Dict[int, Any] = {}
    result = None
    allowed, why_not = can_call_claude(db, today.isoformat()) if use_ai else (False, "AI not requested")
    if allowed:
        prompt = json.dumps({"date": today.isoformat(), "ipos": items,
                             "how_reliable_comparable_odds_have_been": calibration()}, default=str)
        try:
            result = claude_client.structured(IPO_SYSTEM, prompt, IpoBriefOut, effort="high")
            views = {v.company_id: v for v in result.output.ipos}
        except claude_client.ClaudeUnavailable as exc:
            why_not = str(exc)
            result = None
    changed = []
    for item in items:
        o = item["comparable_odds"]
        has_sub = bool(item["subscription"]["total"])
        verdict, confidence, reason = _rules_verdict(item["stage"], o, has_sub)
        view = views.get(item["company_id"])
        row = (db.query(models.IpoOutlook).filter_by(company_id=item["company_id"], as_of_date=today.isoformat(),
                                                     stage=item["stage"]).first())
        previous = row.verdict if row else None
        if row is None:
            row = models.IpoOutlook(company_id=item["company_id"], as_of_date=today.isoformat(), stage=item["stage"])
            db.add(row)
        row.company_name = item["company"]
        row.prob_listing_gain, row.prob_gain_10 = o.get("prob_listing_gain"), o.get("prob_gain_10")
        row.median_gain_pct, row.p25_gain_pct, row.p75_gain_pct = (o.get("median_gain_pct"), o.get("p25_gain_pct"),
                                                                   o.get("p75_gain_pct"))
        row.comparables_n = o.get("n", 0)
        row.details = item
        if view is not None:
            row.verdict, row.confidence, row.source = view.verdict, max(0, min(100, view.confidence)), "claude"
            row.headline, row.summary, row.plan, row.risks = view.headline[:240], view.summary, view.plan, view.risks
        else:
            row.verdict, row.confidence, row.source = verdict, confidence, "rules"
            row.headline = f"{item['company']}: {verdict.replace('_', ' ').title()}"
            row.summary = reason
            row.plan = ("Apply before bidding closes on the last day (5 pm) if the verdict is APPLY; "
                        "the final-day subscription is the most informative number." if item["stage"] == "APPLY"
                        else "Decide in the first minutes after listing (10:00 IST); keep a stop near the issue price.")
            row.risks = "Rule-based outlook (AI unavailable: " + why_not + ")." if use_ai else "Rule-based outlook."
        if previous != row.verdict:
            changed.append(row)
    db.flush()
    for row in changed:
        if row.verdict == "WAIT_FOR_DATA":
            continue
        odds_text = (f" Comparable IPOs: {row.prob_listing_gain:.0f}% listed higher, median {row.median_gain_pct:+.1f}%."
                     if row.prob_listing_gain is not None else "")
        _broadcast(db, f"IPO: {row.company_name} - {row.verdict.replace('_', ' ').lower()}"[:200],
                   f"{row.headline}.{odds_text}"[:400], kind="ipo")
    _finish_run(db, run_row, "OK", f"{len(items)} IPOs reviewed", result,
                {"ipos": [i["company"] for i in items], "why_rules": None if result else why_not})
    return {"ipos": len(items), "source": "claude" if result else "rules", "changed": len(changed)}


def resolve_actuals(db: Session) -> int:
    """Fill in the actual listing gain for outlooks whose IPO has listed (from the history file)."""
    pending = db.query(models.IpoOutlook).filter(models.IpoOutlook.actual_listing_gain_pct.is_(None)).all()
    if not pending:
        return 0
    frame = history.load()
    if frame.empty:
        return 0
    by_symbol = {r.symbol: r.listing_gain_pct for r in frame.itertuples() if not pd.isna(r.listing_gain_pct)}
    done = 0
    for row in pending:
        symbol = (row.details or {}).get("symbol")
        if symbol in by_symbol:
            row.actual_listing_gain_pct = float(by_symbol[symbol])
            done += 1
    if done:
        db.commit()
    return done


# ---------------------------------------------------------------- read models

def outlook_dict(row: models.IpoOutlook) -> Dict[str, Any]:
    return {"id": row.id, "company_id": row.company_id, "company": row.company_name, "as_of_date": row.as_of_date,
            "stage": row.stage, "verdict": row.verdict, "confidence": row.confidence,
            "prob_listing_gain": row.prob_listing_gain, "prob_gain_10": row.prob_gain_10,
            "median_gain_pct": row.median_gain_pct, "p25_gain_pct": row.p25_gain_pct,
            "p75_gain_pct": row.p75_gain_pct, "comparables_n": row.comparables_n, "headline": row.headline,
            "summary": row.summary, "plan": row.plan, "risks": row.risks, "source": row.source,
            "details": row.details or {}, "actual_listing_gain_pct": row.actual_listing_gain_pct,
            "updated_at": to_iso_utc(row.updated_at)}


def latest(db: Session) -> Dict[str, Any]:
    last = db.query(models.IpoOutlook.as_of_date).order_by(models.IpoOutlook.as_of_date.desc()).first()
    rows = (db.query(models.IpoOutlook).filter(models.IpoOutlook.as_of_date == last[0]).all() if last else [])
    order = {"LISTING": 0, "APPLY": 1}
    rows.sort(key=lambda r: (order.get(r.stage, 9), -(r.prob_listing_gain or -1)))
    return {"as_of_date": last[0] if last else None, "outlooks": [outlook_dict(r) for r in rows],
            "history": history.summarize(), "calibration": calibration()}


def track_record(db: Session) -> Dict[str, Any]:
    rows = (db.query(models.IpoOutlook).filter(models.IpoOutlook.actual_listing_gain_pct.isnot(None),
                                               models.IpoOutlook.stage == "APPLY").all())
    latest_per_ipo: Dict[int, models.IpoOutlook] = {}
    for r in sorted(rows, key=lambda x: x.as_of_date):
        latest_per_ipo[r.company_id] = r  # the last outlook before listing is the one that counts
    out = []
    for verdict in ("APPLY", "APPLY_FOR_LISTING_GAIN", "NEUTRAL", "AVOID"):
        group = [r for r in latest_per_ipo.values() if r.verdict == verdict]
        if group:
            gains = [r.actual_listing_gain_pct for r in group]
            out.append({"verdict": verdict, "ipos": len(group),
                        "listed_higher_pct": round(sum(g > 0 for g in gains) / len(gains) * 100, 1),
                        "avg_listing_gain_pct": round(sum(gains) / len(gains), 2)})
    return {"resolved": len(latest_per_ipo), "by_verdict": out,
            "recent": [outlook_dict(r) for r in sorted(latest_per_ipo.values(), key=lambda x: x.as_of_date,
                                                       reverse=True)[:20]]}

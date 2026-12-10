"""The intraday trading agent: brief, continuous review, idea tracking and the end-of-day wrap.

Schedule (IST, trading days):
  09:20          brief   - market mood and what to watch once the opening range completes
  09:35-14:45    review  - every AGENT_REVIEW_MINUTES: scanner candidates -> dossiers -> Claude -> ideas
  09:30-15:20    track   - every 2 minutes, no AI: entry triggered, target/stop hit, expiry, flat-by
  15:35          wrap    - the day's results; the track record updates itself

Every idea Claude proposes is checked against its dossier (levels near real prices, stop below entry
within 0.25-3%, target at least 1R, entry window) and replayed in the Time Machine before it is shown.
Without an Anthropic key (or past the daily call cap) the agent falls back to the rule-based
opening-range plan with a written explanation built from the same numbers.
"""
import logging
from datetime import datetime, time, timedelta
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy.orm import Session

import models
from app.ai import claude_client
from app.core.config import get_settings
from app.core.timeutil import utcnow
from app.domains.agent import dossier as dossier_mod
from app.domains.agent import lessons
from app.domains.agent.prompts import BRIEF_SYSTEM, INTRADAY_SYSTEM, BriefOut, IdeaOut, ReviewOut
from app.domains.notifications.service import notify
from app.domains.trading import rules, scanner
from app.domains.trading import service as trading_service
from app.market import calendar, data_provider, universe

log = logging.getLogger("stockpulse.agent")

OPEN_STATES = ("WATCHING", "ACTIVE", "TARGET1")
CLOSED_STATES = ("TARGET2", "STOPPED", "EXPIRED", "INVALIDATED", "CLOSED_EOD", "BREAKEVEN")
MAX_CANDIDATES = 6
MAX_OPEN_IDEAS = 4
MAX_IDEAS_PER_DAY = 8
REVIEW_COOLDOWN = timedelta(minutes=45)  # don't re-send a passed symbol to Claude for this long
LAST_ENTRY = time(14, 45)


# ---------------------------------------------------------------- helpers

def _today(now: datetime) -> str:
    return calendar.as_ist(now).date().isoformat()


def _hhmm(value: str) -> Optional[time]:
    try:
        return calendar.parse_hhmm(value)
    except Exception:  # noqa: BLE001
        return None


def calls_today(db: Session, session_date: str) -> int:
    return db.query(models.AgentRun).filter(models.AgentRun.session_date == session_date,
                                            models.AgentRun.source == "claude").count()


def can_call_claude(db: Session, session_date: str) -> Tuple[bool, str]:
    if not claude_client.is_configured():
        return False, "Claude is not configured (set ANTHROPIC_API_KEY)"
    cap = get_settings().agent_daily_call_cap
    if calls_today(db, session_date) >= cap:
        return False, f"Daily Claude call cap reached ({cap})"
    return True, ""


def _start_run(db: Session, kind: str, session_date: str) -> models.AgentRun:
    run = models.AgentRun(kind=kind, session_date=session_date, status="RUNNING", source="rules")
    db.add(run)
    db.flush()
    return run


def _finish_run(db: Session, run: models.AgentRun, status: str, summary: str = "",
                result: Optional[claude_client.ClaudeResult] = None, payload: Optional[dict] = None) -> None:
    run.status, run.summary, run.finished_at = status, summary, utcnow()
    if result is not None:
        run.source, run.model = "claude", result.model
        run.input_tokens, run.output_tokens = result.input_tokens, result.output_tokens
        run.cache_read_tokens, run.cost_usd = result.cache_read_tokens, result.cost_usd
    if payload is not None:
        run.payload = payload
    db.commit()


def _recipients(db: Session) -> List[int]:
    """Users who have not turned agent alerts off."""
    off = {row.user_id for row in db.query(models.TradingSettings).filter(
        models.TradingSettings.agent_alerts.is_(False)).all()}
    return [uid for (uid,) in db.query(models.User.id).all() if uid not in off]


def _broadcast(db: Session, title: str, body: str, symbol: Optional[str] = None, kind: str = "agent") -> None:
    for user_id in _recipients(db):
        notify(db, user_id, title, body, kind=kind, symbol=symbol, link="/trade/agent")


def _log_update(idea: models.TradeIdea, text: str, now: datetime) -> None:
    idea.updates = [*(idea.updates or []), {"at": calendar.as_ist(now).strftime("%H:%M"), "text": text}]


def _r_multiple(idea: models.TradeIdea, price: float) -> float:
    risk = idea.entry - idea.stop
    return round((price - idea.entry) / risk, 2) if risk > 0 else 0.0


def idea_dict(idea: models.TradeIdea) -> Dict[str, Any]:
    from app.core.timeutil import to_iso_utc
    risk = idea.entry - idea.stop
    return {
        "id": idea.id, "session_date": idea.session_date, "symbol": idea.symbol, "name": idea.name,
        "status": idea.status, "entry_type": idea.entry_type, "setup": idea.setup,
        "entry": idea.entry, "stop": idea.stop, "target1": idea.target1, "target2": idea.target2,
        "risk_pct": round(risk / idea.entry * 100, 2) if idea.entry else None,
        "reward_risk": idea.reward_risk, "valid_until": idea.valid_until, "confidence": idea.confidence,
        "headline": idea.headline, "rationale": idea.rationale, "how_to_trade": idea.how_to_trade,
        "invalidation": idea.invalidation, "risks": idea.risks, "news_view": idea.news_view,
        "source": idea.source, "model": idea.model, "evidence": idea.evidence or {}, "updates": idea.updates or [],
        "last_price": idea.last_price, "triggered_at": to_iso_utc(idea.triggered_at),
        "exit_price": idea.exit_price, "exit_at": to_iso_utc(idea.exit_at), "exit_reason": idea.exit_reason,
        "result_r": idea.result_r, "shadow": bool(idea.shadow), "open": idea.status in OPEN_STATES, "created_at": to_iso_utc(idea.created_at),
    }


def run_dict(run: models.AgentRun) -> Dict[str, Any]:
    from app.core.timeutil import to_iso_utc
    return {"id": run.id, "kind": run.kind, "session_date": run.session_date, "status": run.status,
            "source": run.source, "model": run.model, "started_at": to_iso_utc(run.started_at),
            "finished_at": to_iso_utc(run.finished_at), "candidates": run.candidates,
            "ideas_created": run.ideas_created, "summary": run.summary, "cost_usd": run.cost_usd,
            "payload": run.payload or {}}


# ---------------------------------------------------------------- validation

class Rejected(ValueError):
    pass


def validate_idea(raw: IdeaOut, dossier: Dict[str, Any], now: datetime,
                  min_rr: float = 1.0) -> Dict[str, Any]:
    """Check a proposed TAKE against the dossier and the desk's rules; return clean, tick-rounded levels."""
    intra = dossier["intraday"]
    price = float(intra["price"])
    if raw.entry_type is None or raw.entry is None or raw.stop is None or raw.target1 is None:
        raise Rejected("missing entry, stop or target")
    entry, stop, t1 = rules.round_tick(raw.entry), rules.floor_tick(raw.stop), rules.round_tick(raw.target1)
    t2 = rules.round_tick(raw.target2) if raw.target2 else None
    if raw.entry_type == "BREAKOUT" and not (price * 0.997 <= entry <= price * 1.02):
        raise Rejected(f"breakout entry ₹{entry} is not just above the price ₹{price}")
    if raw.entry_type == "PULLBACK" and not (price * 0.98 <= entry <= price * 1.002):
        raise Rejected(f"pullback entry ₹{entry} is not just below the price ₹{price}")
    if raw.entry_type == "NOW" and abs(entry / price - 1) > 0.004:
        raise Rejected(f"'now' entry ₹{entry} is not at the price ₹{price}")
    if not stop < entry:
        raise Rejected("stop is not below the entry")
    risk_pct = (entry - stop) / entry * 100
    if risk_pct < 0.25 or risk_pct > 3.0:
        raise Rejected(f"stop distance {risk_pct:.2f}% is outside 0.25-3%")
    if stop < float(intra["day_low"]) * 0.97:
        raise Rejected("stop is far below today's low")
    reward_risk = (t1 - entry) / (entry - stop)
    if reward_risk < min_rr:
        raise Rejected(f"target 1 gives {reward_risk:.2f}R, below {min_rr}R")
    if t2 is not None and t2 <= t1:
        t2 = None
    until = _hhmm(raw.valid_until or "") or time(15, 0)
    until = min(until, time(15, 0))
    now_t = calendar.as_ist(now).time()
    if until <= now_t:
        raise Rejected("valid-until time has already passed")
    if not (time(9, 30) <= now_t <= LAST_ENTRY):
        raise Rejected("outside the agent's entry window (09:30-14:45)")
    return {"entry": entry, "stop": stop, "target1": t1, "target2": t2, "reward_risk": round(reward_risk, 2),
            "valid_until": until.strftime("%H:%M"), "confidence": max(1, min(95, int(raw.confidence)))}


def _time_machine(symbol: str, entry: float, stop: float, target: float) -> Optional[Dict[str, Any]]:
    try:
        result = trading_service.run_time_machine(symbol, entry=entry, stop=stop, target=target, entry_time=None,
                                                  settings=rules.RiskSettings())
        return result["snapshot"]
    except Exception as exc:  # noqa: BLE001
        log.info("time machine skipped for %s: %s", symbol, exc)
        return None


# ---------------------------------------------------------------- candidates

def _open_ideas(db: Session, session_date: str, include_shadow: bool = False) -> List[models.TradeIdea]:
    q = db.query(models.TradeIdea).filter(models.TradeIdea.session_date == session_date,
                                          models.TradeIdea.status.in_(OPEN_STATES))
    if not include_shadow:
        q = q.filter(models.TradeIdea.shadow.is_(False))
    return q.order_by(models.TradeIdea.created_at).all()


def _real_today(db: Session, session_date: str):
    return db.query(models.TradeIdea).filter(models.TradeIdea.session_date == session_date,
                                             models.TradeIdea.shadow.is_(False))


def _recently_reviewed(db: Session, session_date: str, now: datetime) -> Dict[str, str]:
    """symbol -> last decision, for symbols reviewed within the cooldown."""
    since = utcnow() - REVIEW_COOLDOWN
    out: Dict[str, str] = {}
    runs = (db.query(models.AgentRun).filter(models.AgentRun.session_date == session_date,
                                             models.AgentRun.kind == "review",
                                             models.AgentRun.started_at >= since).all())
    for run in runs:
        for item in (run.payload or {}).get("decisions", []):
            out[item.get("symbol")] = item.get("decision")
    return out


def pick_candidates(db: Session, session_date: str, now: datetime) -> Tuple[List[Dict[str, Any]], Dict]:
    scan = scanner.scan_live(universe.DEFAULT_INDEX, 200, 25)
    taken = {i.symbol for i in db.query(models.TradeIdea).filter(models.TradeIdea.session_date == session_date)}
    recent = _recently_reviewed(db, session_date, now)
    picks = []
    for row in scan.get("top", []):
        if row["symbol"] in taken or recent.get(row["symbol"]) == "PASS":
            continue
        if row["signal"] == "STRONG" or (row["signal"] == "WATCH" and row["score"] >= 55):
            picks.append(row)
        if len(picks) >= MAX_CANDIDATES:
            break
    return picks, scan


# ---------------------------------------------------------------- review

def _rules_ideas(candidates: List[Dict[str, Any]], dossiers: Dict[str, Dict], now: datetime) -> List[IdeaOut]:
    """Fallback without Claude: the opening-range plan for confirmed breakouts, explained from the data."""
    out = []
    for row in candidates:
        d = dossiers.get(row["symbol"])
        if not d or row["signal"] != "STRONG":
            continue
        intra = d["intraday"]
        orh, orl = intra["opening_range_15m"]["high"], intra["opening_range_15m"]["low"]
        if not orh or not orl:
            continue
        price = intra["price"]
        entry = max(price, orh)
        stop = max(intra["opening_range_15m"]["mid"] or orl, intra["vwap"] * 0.998 if intra["vwap"] < entry else orl)
        if entry - stop <= 0:
            continue
        res = [x for x in intra["swing_levels_5m"]["resistance"] if x > entry]
        t1 = max(entry + 1.5 * (entry - stop), res[0] if res else 0)
        out.append(IdeaOut(
            symbol=row["symbol"], decision="TAKE", setup="Opening-range breakout (rule-based)", entry_type="NOW",
            entry=entry, stop=stop, target1=t1, target2=entry + 2.5 * (entry - stop),
            valid_until=(calendar.as_ist(now) + timedelta(minutes=60)).strftime("%H:%M"), confidence=55,
            headline=f"{row['symbol']} broke its 15-minute range high ₹{orh} with volume",
            rationale=(f"Price ₹{price} is above the opening-range high ₹{orh} and VWAP ₹{intra['vwap']}; "
                       f"5m trend {intra['trend_5m']}, 15m trend {intra['trend_15m']}; last bar volume "
                       f"{intra.get('last_bar_volume_x_avg')}x average. {', '.join(row.get('reasons', []))}."),
            how_to_trade=(f"Buy near ₹{entry:.2f}; stop ₹{stop:.2f} (below the range mid / VWAP); book half at "
                          f"₹{t1:.2f}, move the stop to entry, exit the rest by 15:15."),
            invalidation=f"A 5-minute close back below ₹{orh} before entry.",
            risks="Rule-based plan without AI review; check the chart and news yourself.",
            news_view="Not reviewed (AI off)."))
    return out


def _review_prompt(now: datetime, regime: Dict[str, Any], market: Optional[Dict[str, Any]],
                   open_ideas: List[models.TradeIdea], dossiers: List[Dict[str, Any]], recent: Dict[str, str],
                   lesson_lines: List[str], slots: int) -> str:
    import json
    ist = calendar.as_ist(now)
    lines = [f"Time: {ist.strftime('%A %d %b %Y, %H:%M')} IST. Entries allowed until 14:45; everything is "
             f"flat by 15:15.",
             f"Market mood: {regime.get('market_regime')} (score {regime.get('regime_score')}, "
             f"live={regime.get('live')}).",
             f"NIFTY 50 now: {json.dumps(market) if market else 'unavailable'}.",
             f"Open ideas already on the desk ({len(open_ideas)}): " +
             (", ".join(f"{i.symbol} {i.status} entry {i.entry}" for i in open_ideas) or "none") + ".",
             f"Symbols you looked at recently and their decision: {json.dumps(recent) if recent else 'none'}.",
             f"Desk limit: at most {slots} new TAKE ideas now.",
             "", "Lessons this desk learned from its own losing trades. ENFORCED lessons are checked by the "
             "app: a TAKE that breaks one is not sent. Treat 'watch' lessons as strong warnings:",
             *lesson_lines, "", "Candidate dossiers (computed by the app):"]
    for d in dossiers:
        lines.append(json.dumps(d, separators=(",", ":"), default=str))
    lines.append("\nReturn one entry in ideas for every candidate (TAKE, WATCH or PASS).")
    return "\n".join(lines)


def screen(proposals: List[IdeaOut], dossiers: Dict[str, Dict], market: Optional[Dict[str, Any]], now: datetime,
           statuses: Dict[str, str], slots: int, standing_aside: bool = False):
    """Pure: validate each TAKE and check it against the active lessons.

    Returns (send, shadow, rejected, decisions). `send` and `shadow` hold (raw, clean_levels, context,
    broken_lessons). While standing aside every valid TAKE goes to `shadow`.
    """
    send, shadow, rejected, decisions = [], [], [], []
    for raw in proposals:
        if raw.symbol not in dossiers:
            continue
        decisions.append({"symbol": raw.symbol, "decision": raw.decision, "headline": raw.headline,
                          "confidence": raw.confidence})
        if raw.decision != "TAKE":
            continue
        try:
            clean = validate_idea(raw, dossiers[raw.symbol], now)
        except Rejected as exc:
            rejected.append({"symbol": raw.symbol, "reason": str(exc)})
            continue
        ctx = lessons.entry_context(dossiers[raw.symbol], market, now, clean["entry"], clean["stop"])
        broken = lessons.violations(ctx, statuses)
        if broken or standing_aside:
            shadow.append((raw, clean, ctx, broken))
            if broken:
                rejected.append({"symbol": raw.symbol, "reason": "breaks a lesson: " +
                                 "; ".join(b["title"] for b in broken)})
        elif len(send) < slots:
            send.append((raw, clean, ctx, broken))
    return send, shadow, rejected, decisions


def _status_today(db: Session, session_date: str) -> Optional[str]:
    last = (db.query(models.AgentRun).filter(models.AgentRun.session_date == session_date,
                                             models.AgentRun.kind == "review")
            .order_by(models.AgentRun.started_at.desc()).first())
    return last.status if last else None


def _make_idea(db: Session, run: models.AgentRun, session_date: str, raw: IdeaOut, clean: Dict[str, Any],
               ctx: Dict[str, Any], broken: List[Dict[str, str]], d: Dict[str, Any], regime: Dict[str, Any],
               result, shadow: bool, now: datetime) -> models.TradeIdea:
    tm = None if shadow else _time_machine(raw.symbol, clean["entry"], clean["stop"], clean["target1"])
    idea = models.TradeIdea(
        run_id=run.id, session_date=session_date, symbol=raw.symbol, name=d["name"], status="WATCHING",
        entry_type=raw.entry_type or "BREAKOUT", setup=raw.setup[:120], headline=raw.headline[:240],
        rationale=raw.rationale, how_to_trade=raw.how_to_trade, invalidation=raw.invalidation,
        risks=raw.risks, news_view=raw.news_view, source="claude" if result else "rules",
        model=result.model if result else None, last_price=d["intraday"]["price"], shadow=shadow,
        evidence={"price_at_idea": d["intraday"]["price"], "vwap": d["intraday"]["vwap"],
                  "opening_range": d["intraday"]["opening_range_15m"], "trend_5m": d["intraday"]["trend_5m"],
                  "trend_15m": d["intraday"]["trend_15m"], "rsi14_5m": d["intraday"]["rsi14_5m"],
                  "daily_structure": d["daily"].get("daily_structure"),
                  "regime": regime.get("market_regime"), "time_machine": tm,
                  "news": [n["title"] for n in d["news"][:3]], "context": ctx,
                  "blocked_by": [b["key"] for b in broken] or (["market_wide"] if shadow else []),
                  "last_bar": d["intraday"].get("last_bar_iso")},
        **clean)
    if idea.entry_type == "NOW":
        idea.status, idea.triggered_at = "ACTIVE", utcnow()
    db.add(idea)
    db.flush()
    if shadow:
        _log_update(idea, "Not sent (shadow): " + ("; ".join(b["title"] for b in broken) or
                                                    "the desk was standing aside"), now)
        for b in broken:
            lessons.note_block(db, b["key"])
        return idea
    _log_update(idea, "Idea created" + (" and entered at the current price" if idea.status == "ACTIVE" else ""), now)
    verb = {"BREAKOUT": "buy above", "PULLBACK": "buy on a dip to", "NOW": "buy now near"}[idea.entry_type]
    tm_note = (f" Past replays: target first {tm['p_target']:.0f}% of the time." if tm and tm.get("p_target")
               is not None else "")
    _broadcast(db, f"Trade idea: {idea.symbol} - {verb} ₹{idea.entry:.2f}",
               f"Stop ₹{idea.stop:.2f}, target ₹{idea.target1:.2f}"
               f"{f' / ₹{idea.target2:.2f}' if idea.target2 else ''}, valid till {idea.valid_until}. "
               f"Confidence {idea.confidence}%.{tm_note} {idea.headline}", symbol=idea.symbol)
    return idea


def review(db: Session, now: Optional[datetime] = None, force: bool = False) -> Dict[str, Any]:
    now = calendar.as_ist(now or calendar.now_ist())
    session_date = _today(now)
    if not force and not (calendar.is_market_open(now) and time(9, 30) <= now.time() <= LAST_ENTRY):
        return {"skipped": "outside the review window"}
    previous = _status_today(db, session_date)
    losses = _real_today(db, session_date).filter(models.TradeIdea.result_r < 0).count()
    if losses >= lessons.MAX_LOSSES_PER_DAY:
        if previous != "STOPPED":
            run = _start_run(db, "review", session_date)
            msg = (f"Stopped for the day after {losses} losing trades. A bad day stays small; "
                   "open ideas are still tracked.")
            _finish_run(db, run, "STOPPED", msg)
            _broadcast(db, "Agent stopped for today", msg)
            db.commit()
        return {"skipped": "daily loss limit"}
    open_ideas = _open_ideas(db, session_date)
    made_today = _real_today(db, session_date).count()
    if len(open_ideas) >= MAX_OPEN_IDEAS or made_today >= MAX_IDEAS_PER_DAY:
        return {"skipped": "desk is full for now"}
    statuses = lessons.statuses(db)
    market = lessons.market_context(now)
    market_ctx = {"market_above_vwap": market["above_vwap"] if market else None,
                  "market_slope_30m_pct": market["slope_30m_pct"] if market else None,
                  "time": now.strftime("%H:%M")}
    aside = lessons.violations(market_ctx, statuses, market_only=True)
    candidates, scan = pick_candidates(db, session_date, now)
    if not candidates and not aside:
        return {"skipped": "no candidates", "scanned": scan.get("symbols_with_data")}
    run = _start_run(db, "review", session_date)
    run.candidates = len(candidates)
    dossiers: Dict[str, Dict] = {}
    for row in candidates:
        try:
            dossiers[row["symbol"]] = dossier_mod.build(row["symbol"], now, scan_row=row)
        except Exception as exc:  # noqa: BLE001
            log.info("dossier failed for %s: %s", row["symbol"], exc)
    from app.market.regime import current_market_regime
    regime = current_market_regime()
    slots = min(MAX_OPEN_IDEAS - len(open_ideas), MAX_IDEAS_PER_DAY - made_today, lessons.MAX_NEW_PER_REVIEW)
    result, why_not = None, ""
    if aside:
        # The market breaks an enforced lesson: no AI call, no ideas sent. The rule-based plans are
        # still tracked as shadows so the lesson keeps being tested against what would have happened.
        why_not = "standing aside: " + "; ".join(v["rule"] for v in aside)
        proposals = _rules_ideas(candidates, dossiers, now)
        market_read = (f"Standing aside. {' '.join(v['rule'] for v in aside)} NIFTY {market['price']} vs VWAP "
                       f"{market['vwap']} ({market['vs_vwap_pct']:+.2f}%), {market['slope_30m_pct']:+.2f}% in 30 "
                       "minutes." if market else f"Standing aside. {' '.join(v['rule'] for v in aside)}")
    else:
        if not dossiers:
            _finish_run(db, run, "ERROR", "No usable data for the candidates")
            return {"error": "no data"}
        allowed, why_not = can_call_claude(db, session_date)
        if allowed:
            try:
                prompt = _review_prompt(now, regime, market, open_ideas, list(dossiers.values()),
                                        _recently_reviewed(db, session_date, now), lessons.for_prompt(db), slots)
                result = claude_client.structured(INTRADAY_SYSTEM, prompt, ReviewOut, effort="high")
                review_out: ReviewOut = result.output
                proposals, market_read = review_out.ideas, review_out.market_read
            except claude_client.ClaudeUnavailable as exc:
                why_not = str(exc)
                result = None
        if result is None:
            proposals = _rules_ideas(candidates, dossiers, now)
            market_read = f"Rule-based review ({why_not})."
    send, shadow, rejected, decisions = screen(proposals, dossiers, market, now, statuses, slots,
                                               standing_aside=bool(aside))
    shadows_today = db.query(models.TradeIdea).filter(models.TradeIdea.session_date == session_date,
                                                      models.TradeIdea.shadow.is_(True)).count()
    seen = {sym for (sym,) in db.query(models.TradeIdea.symbol).filter(models.TradeIdea.session_date == session_date)}
    shadow = [item for item in shadow if item[0].symbol not in seen]
    created = [_make_idea(db, run, session_date, *item, dossiers[item[0].symbol], regime, result, False, now)
               for item in send]
    for item in shadow[:max(0, MAX_IDEAS_PER_DAY - shadows_today)]:
        _make_idea(db, run, session_date, *item, dossiers[item[0].symbol], regime, result, True, now)
    run.ideas_created = len(created)
    status = "STAND_ASIDE" if aside else "OK"
    if aside and previous != "STAND_ASIDE":
        _broadcast(db, "Agent standing aside", market_read[:400])
    elif not aside and previous == "STAND_ASIDE":
        _broadcast(db, "Agent back to scanning", "The market conditions that kept it out have cleared.")
    _finish_run(db, run, status, market_read, result,
                {"decisions": decisions, "rejected": rejected, "why_rules": None if result else why_not,
                 "market": market, "standing_aside": [v["key"] for v in aside],
                 "shadows": [i[0].symbol for i in shadow], "candidates": [c["symbol"] for c in candidates]})
    return {"run_id": run.id, "candidates": len(candidates), "created": [i.symbol for i in created],
            "shadows": [i[0].symbol for i in shadow], "standing_aside": bool(aside),
            "rejected": rejected, "source": "claude" if result else "rules"}


# ---------------------------------------------------------------- tracking (no AI)

def _bars_after(symbol: str, last_bar: Optional[str], now: datetime):
    """Today's completed 5-minute bars that start after `last_bar` (ISO, IST)."""
    from app.domains.trading import setups
    frame = data_provider.intraday(symbol, period="1d", interval="5m")
    _, bars, is_today = setups.completed_session_bars(frame, now, 5)
    if not is_today or bars.empty:
        return bars.iloc[0:0]
    if last_bar:
        bars = bars[bars.index > datetime.fromisoformat(last_bar)]
    return bars


def _close(idea: models.TradeIdea, status: str, price: float, reason: str, now: datetime) -> None:
    idea.status, idea.exit_price, idea.exit_reason, idea.exit_at = status, round(price, 2), reason, utcnow()
    r_now = _r_multiple(idea, price)
    if any(u["text"].startswith("Target 1 hit") for u in (idea.updates or [])):
        t1_r = _r_multiple(idea, idea.target1)
        idea.result_r = round((t1_r + r_now) / 2, 2)  # half booked at target 1
    else:
        idea.result_r = r_now
    _log_update(idea, f"{reason} at ₹{price:.2f} ({idea.result_r:+.2f}R)", now)


def track_idea(idea: models.TradeIdea, bars, now: datetime) -> List[Tuple[str, str]]:
    """Walk new completed bars through the idea's state machine. Returns (title, body) events."""
    events: List[Tuple[str, str]] = []
    until = _hhmm(idea.valid_until) or time(15, 0)
    for idx, bar in bars.iterrows():
        bar_end = (idx + timedelta(minutes=5)).time()
        hi, lo, cl = float(bar.High), float(bar.Low), float(bar.Close)
        idea.last_price = cl
        if idea.status == "WATCHING":
            # A pullback buy sits above its stop, so a bar reaching the stop passed the entry first.
            if lo <= idea.stop and idea.entry_type != "PULLBACK":
                idea.status = "INVALIDATED"
                _log_update(idea, f"Price fell to the stop ₹{idea.stop:.2f} before the entry triggered", now)
                events.append((f"{idea.symbol}: idea cancelled", "Price reached the stop level before the entry "
                               "triggered. No trade."))
                break
            # Breakout: a completed bar closes above the entry. Pullback: a bar trades down to the entry.
            triggered = (cl > idea.entry) if idea.entry_type == "BREAKOUT" else (lo <= idea.entry)
            if triggered and bar_end <= until:
                idea.status, idea.triggered_at = "ACTIVE", utcnow()
                idea.high_since_entry, idea.low_since_entry = hi, lo
                _log_update(idea, f"Entry triggered at ₹{idea.entry:.2f} ({idx.strftime('%H:%M')} bar)", now)
                events.append((f"{idea.symbol}: entry triggered at ₹{idea.entry:.2f}",
                               f"Stop ₹{idea.stop:.2f}. Book half at ₹{idea.target1:.2f}. {(idea.how_to_trade or "")[:200]}"))
                if idea.entry_type == "PULLBACK" and lo <= idea.stop:  # same bar ran through the stop
                    _close(idea, "STOPPED", idea.stop, "Stop hit in the entry bar", now)
                    events.append((f"{idea.symbol}: stop hit at ₹{idea.stop:.2f}", "Exit the position (-1R)."))
                    break
                continue
            if bar_end > until:
                idea.status = "EXPIRED"
                _log_update(idea, f"Expired at {until.strftime('%H:%M')} without an entry", now)
                events.append((f"{idea.symbol}: idea expired", "The entry did not trigger in time. No trade."))
                break
            continue
        if idea.status in ("ACTIVE", "TARGET1"):
            idea.high_since_entry = max(idea.high_since_entry or hi, hi)
            idea.low_since_entry = min(idea.low_since_entry or lo, lo)
            stop_now = idea.entry if idea.status == "TARGET1" else idea.stop
            if lo <= stop_now:  # stop first when a bar touches both (conservative)
                if idea.status == "TARGET1":
                    _close(idea, "BREAKEVEN", stop_now, "Rest exited at entry (stop moved up)", now)
                    events.append((f"{idea.symbol}: rest closed at entry",
                                   f"Half was booked at target 1; the rest exited at ₹{stop_now:.2f}."))
                else:
                    _close(idea, "STOPPED", stop_now, "Stop hit", now)
                    events.append((f"{idea.symbol}: stop hit at ₹{stop_now:.2f}",
                                   "Exit the position. The loss was planned and limited (-1R)."))
                break
            if idea.status == "ACTIVE" and hi >= idea.target1:
                idea.status = "TARGET1"
                _log_update(idea, f"Target 1 hit at ₹{idea.target1:.2f}; stop moved to entry", now)
                events.append((f"{idea.symbol}: target 1 hit ₹{idea.target1:.2f}",
                               "Book half. Move the stop on the rest to your entry price" +
                               (f"; next target ₹{idea.target2:.2f}." if idea.target2 else ".")))
                if not idea.target2:
                    _close(idea, "TARGET2", idea.target1, "Target hit", now)
                    break
            if idea.status == "TARGET1" and idea.target2 and hi >= idea.target2:
                _close(idea, "TARGET2", idea.target2, "Target 2 hit", now)
                events.append((f"{idea.symbol}: target 2 hit ₹{idea.target2:.2f}", "Exit the rest. Trade complete."))
                break
            if bar_end >= time(15, 15):
                _close(idea, "CLOSED_EOD", cl, "Flat-by 15:15", now)
                events.append((f"{idea.symbol}: closed at 15:15", f"Exited at ₹{cl:.2f} ({idea.result_r:+.2f}R)."))
                break
    return events


def track(db: Session, now: Optional[datetime] = None) -> Dict[str, Any]:
    now = calendar.as_ist(now or calendar.now_ist())
    session_date = _today(now)
    ideas = _open_ideas(db, session_date, include_shadow=True)
    if not ideas:
        return {}
    changed = 0
    for idea in ideas:
        evidence = dict(idea.evidence or {})
        try:
            bars = _bars_after(idea.symbol, evidence.get("last_bar"), now)
        except Exception as exc:  # noqa: BLE001
            log.info("tracking %s failed: %s", idea.symbol, exc)
            continue
        if bars.empty:
            continue
        before = idea.status
        for title, body in track_idea(idea, bars, now):
            if not idea.shadow:  # shadow ideas move silently
                _broadcast(db, title, body, symbol=idea.symbol)
        if idea.status != before:
            changed += 1
        evidence["last_bar"] = bars.index[-1].isoformat()
        idea.evidence = evidence
    db.commit()
    return {"tracked": len(ideas), "changed": changed} if changed else {}


# ---------------------------------------------------------------- brief and wrap

def brief(db: Session, now: Optional[datetime] = None, force: bool = False) -> Dict[str, Any]:
    import json
    now = calendar.as_ist(now or calendar.now_ist())
    session_date = _today(now)
    if not force and not calendar.is_trading_day(now.date()):
        return {"skipped": "holiday"}
    if not force and db.query(models.AgentRun).filter_by(kind="brief", session_date=session_date, status="OK").count():
        return {"skipped": "already written"}
    from app.market.regime import current_market_regime
    run = _start_run(db, "brief", session_date)
    regime = current_market_regime()
    indices = {}
    for label, ticker in (("NIFTY 50", "^NSEI"), ("NIFTY BANK", "^NSEBANK"), ("INDIA VIX", "^INDIAVIX")):
        try:
            indices[label] = data_provider.index_quote(ticker)
        except Exception:  # noqa: BLE001
            indices[label] = None
    try:
        scan = scanner.scan_live(universe.DEFAULT_INDEX, 200, 10)
        early = [{k: r.get(k) for k in ("symbol", "signal", "score", "change_percent", "volume_ratio")}
                 for r in scan.get("top", [])[:10]]
    except Exception:  # noqa: BLE001
        early = []
    from app.news.service import fetch_rss
    headlines = [n["title"] for n in fetch_rss(["Indian stock market today Sensex Nifty", "NSE stocks to watch"],
                                               limit=10)]
    allowed, why_not = can_call_claude(db, session_date)
    result = None
    if allowed:
        prompt = json.dumps({"time_ist": now.strftime("%A %d %b %Y %H:%M"), "indices": indices,
                             "market_mood": {k: regime.get(k) for k in ("market_regime", "regime_score", "live")},
                             "scanner_first_minutes": early, "headlines": headlines}, default=str)
        try:
            result = claude_client.structured(BRIEF_SYSTEM, prompt, BriefOut, effort="medium")
        except claude_client.ClaudeUnavailable as exc:
            why_not = str(exc)
    if result is not None:
        out: BriefOut = result.output
        payload = out.model_dump()
        summary = out.headline
    else:
        mood = regime.get("market_regime") or "NEUTRAL"
        payload = {"headline": f"Market mood: {mood}", "market_mood": f"Regime model says {mood} "
                   f"(score {regime.get('regime_score')}).", "what_to_expect": "AI brief unavailable: " + why_not,
                   "plan_for_today": ["Wait for the 15-minute opening range (09:30) before any entry.",
                                      "Take only setups with a clear stop and at least 1.5R to the next level.",
                                      "Be flat by 15:15."],
                   "stocks_in_focus": [r["symbol"] for r in early[:5]]}
        summary = payload["headline"]
    payload["indices"] = indices
    payload["headlines"] = headlines[:6]
    _finish_run(db, run, "OK", summary, result, payload)
    _broadcast(db, f"Morning brief: {summary}"[:200], (payload.get("what_to_expect") or "")[:400])
    db.commit()
    return {"run_id": run.id, "source": "claude" if result else "rules"}


def wrap(db: Session, now: Optional[datetime] = None) -> Dict[str, Any]:
    """Close the day, write a post-mortem for every loss, and update the lessons from the results."""
    now = calendar.as_ist(now or calendar.now_ist())
    session_date = _today(now)
    ideas = db.query(models.TradeIdea).filter(models.TradeIdea.session_date == session_date).all()
    if not ideas:
        changes = lessons.refresh(db, now)
        return {"skipped": "no ideas today", "lesson_changes": changes}
    for idea in ideas:  # anything still open after the close is resolved at its last price
        if idea.status == "WATCHING":
            idea.status = "EXPIRED"
            _log_update(idea, "Expired at the close without an entry", now)
        elif idea.status in ("ACTIVE", "TARGET1"):
            _close(idea, "CLOSED_EOD", idea.last_price or idea.entry, "Flat-by (wrap-up)", now)
    market = lessons.market_context(now)
    for idea in ideas:
        if idea.result_r is not None and idea.result_r < 0:
            evidence = dict(idea.evidence or {})
            evidence["post_mortem"] = lessons.post_mortem(idea, market)
            idea.evidence = evidence
    db.commit()
    changes = lessons.refresh(db, now)
    real = [i for i in ideas if not i.shadow]
    shadows = [i for i in ideas if i.shadow and i.result_r is not None]
    traded = [i for i in real if i.result_r is not None]
    run = _start_run(db, "wrap", session_date)
    total_r = round(sum(i.result_r for i in traded), 2)
    wins = sum(1 for i in traded if i.result_r > 0)
    summary = (f"{len(real)} ideas sent, {len(traded)} triggered: {wins} winners, {len(traded) - wins} losers or "
               f"flat; net {total_r:+.2f}R.")
    if shadows:
        avoided = round(sum(i.result_r for i in shadows), 2)
        summary += (f" Lessons held back {len(shadows)} trade{'s' if len(shadows) != 1 else ''} that would have made "
                    f"{avoided:+.2f}R.")
    for change in changes:
        summary += f" Lesson '{change['title']}' is now {change['to'].lower()}."
    losers = [i for i in traded if i.result_r < 0]
    if losers:
        from collections import Counter
        causes = Counter(r for i in losers for r in (i.evidence or {}).get("post_mortem", [])
                         if not r.startswith("No rule"))
        if causes:
            reason, count = causes.most_common(1)[0]
            summary += f" Most common cause of today's losses ({count} of {len(losers)}): {reason}"
    _finish_run(db, run, "OK", summary, payload={"ideas": [idea_dict(i) for i in ideas], "lesson_changes": changes})
    _broadcast(db, "Today's agent results", summary[:500])
    db.commit()
    return {"summary": summary, "lesson_changes": changes}


# ---------------------------------------------------------------- read models

def today(db: Session, now: Optional[datetime] = None) -> Dict[str, Any]:
    now = calendar.as_ist(now or calendar.now_ist())
    session_date = _today(now)
    latest_date = session_date
    if not db.query(models.AgentRun).filter_by(session_date=session_date).count():
        last = db.query(models.AgentRun).order_by(models.AgentRun.started_at.desc()).first()
        latest_date = last.session_date if last else session_date
    runs = (db.query(models.AgentRun).filter(models.AgentRun.session_date == latest_date)
            .order_by(models.AgentRun.started_at.desc()).all())
    all_ideas = (db.query(models.TradeIdea).filter(models.TradeIdea.session_date == latest_date)
                 .order_by(models.TradeIdea.created_at.desc()).all())
    ideas = [i for i in all_ideas if not i.shadow]
    shadows = [i for i in all_ideas if i.shadow]
    brief_run = next((r for r in runs if r.kind == "brief" and r.status == "OK"), None)
    settings = get_settings()
    return {
        "session_date": latest_date, "is_today": latest_date == session_date,
        "market": calendar.market_status(now), "ai": {
            "configured": claude_client.is_configured(), "model": settings.agent_model,
            "calls_today": calls_today(db, session_date), "daily_cap": settings.agent_daily_call_cap,
            "review_minutes": settings.agent_review_minutes,
            "cost_today_usd": round(sum(r.cost_usd for r in runs if r.session_date == session_date), 4)},
        "brief": run_dict(brief_run) if brief_run else None,
        "ideas": [idea_dict(i) for i in ideas],
        "shadow_ideas": [idea_dict(i) for i in shadows],
        "desk": _desk_state(runs, now if latest_date == session_date else None),
        "lessons": [lessons.lesson_dict(r) for r in lessons.ensure(db)],
        "runs": [run_dict(r) for r in runs if r.kind != "brief"][:30],
    }


def _desk_state(runs: List[models.AgentRun], now: Optional[datetime]) -> Dict[str, Any]:
    last = next((r for r in runs if r.kind == "review"), None)
    state = {"STAND_ASIDE": "standing_aside", "STOPPED": "stopped"}.get(last.status if last else "", "scanning")
    return {"state": state, "reason": last.summary if last and state != "scanning" else None,
            "market": (last.payload or {}).get("market") if last else None}


def track_record(db: Session, days: int = 90) -> Dict[str, Any]:
    since = (calendar.now_ist() - timedelta(days=days)).date().isoformat()
    all_ideas = db.query(models.TradeIdea).filter(models.TradeIdea.session_date >= since).all()
    ideas = [i for i in all_ideas if not i.shadow]
    blocked = [i for i in all_ideas if i.shadow and i.result_r is not None]
    traded = [i for i in ideas if i.result_r is not None]

    def stats(rows):
        if not rows:
            return {"trades": 0}
        wins = [r for r in rows if r.result_r > 0]
        return {"trades": len(rows), "win_rate": round(len(wins) / len(rows) * 100, 1),
                "avg_r": round(sum(r.result_r for r in rows) / len(rows), 2),
                "total_r": round(sum(r.result_r for r in rows), 2),
                "target1_rate": round(sum(1 for r in rows if r.status in ("TARGET2", "BREAKEVEN") or
                                          any(u["text"].startswith("Target 1 hit") for u in (r.updates or [])))
                                      / len(rows) * 100, 1)}

    buckets = []
    for lo, hi in ((0, 55), (55, 65), (65, 75), (75, 101)):
        rows = [r for r in traded if lo <= r.confidence < hi]
        buckets.append({"confidence": f"{lo}-{min(hi, 100) - (1 if hi <= 100 else 0)}", **stats(rows)})
    by_day: Dict[str, float] = {}
    for r in sorted(traded, key=lambda x: x.session_date):
        by_day[r.session_date] = round(by_day.get(r.session_date, 0) + r.result_r, 2)
    cost = db.query(models.AgentRun).filter(models.AgentRun.session_date >= since).all()
    return {"days": days, "ideas": len(ideas), "triggered": len(traded),
            "never_triggered": sum(1 for i in ideas if i.status in ("EXPIRED", "INVALIDATED")),
            "overall": stats(traded), "by_source": {s: stats([r for r in traded if r.source == s])
                                                    for s in ("claude", "rules")},
            "by_confidence": buckets, "daily_r": [{"date": d, "r": v} for d, v in by_day.items()],
            "ai_cost_usd": round(sum(r.cost_usd for r in cost), 2),
            "held_back": {**stats(blocked), "note": "Trades the lessons stopped. A negative total is money saved; "
                          "a positive one means a lesson is costing trades and will be relaxed if it lasts."},
            "note": "Results assume the plan was followed exactly: entry at the trigger, half booked at target 1, "
                    "stop to entry after target 1, exit by 15:15. Fees and slippage are not included."}

"""Paper-trading service: settings, analysis, sizing, risk gate, order lifecycle, monitoring
and the flat-by square-off. No broker orders are ever sent."""
import logging
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

import models
from app.core.errors import AppError, UpstreamError
from app.core.timeutil import IST, UTC, to_iso_utc, utcnow
from app.domains.alerts.service import create_plan_alerts, deactivate_plan_alerts
from app.domains.notifications.service import notify
from app.domains.trading import rules, setups, timemachine
from app.domains.trading.journal import journal_stats, trade_r
from app.market import calendar, data_provider, universe
from app.market.regime import current_market_regime

log = logging.getLogger("stockpulse.trading")
PAPER_WARNING = "Paper simulation only: fills use delayed quotes; gaps, slippage, fees and taxes are not modelled."


# ---------------------------------------------------------------- settings

def settings_row(db: Session, user: models.User) -> models.TradingSettings:
    row = db.query(models.TradingSettings).filter_by(user_id=user.id).first()
    if row is None:
        row = models.TradingSettings(user_id=user.id)
        for name, f in rules.RiskSettings.__dataclass_fields__.items():
            default = f.default_factory() if callable(f.default_factory) else f.default  # type: ignore[misc]
            setattr(row, name, default)
    return row


def risk_settings(db: Session, user: models.User) -> rules.RiskSettings:
    return rules.RiskSettings.from_row(settings_row(db, user))


def save_settings(db: Session, user: models.User, values: Dict[str, Any]) -> rules.RiskSettings:
    for key in ("no_entries_before", "no_entries_after", "flat_by"):
        if key in values:
            calendar.parse_hhmm(values[key])
    window = rules.window_from(values.get("no_entries_before", "09:30"), values.get("no_entries_after", "15:00"),
                               values.get("flat_by", "15:15"))
    if not window.no_entries_before < window.no_entries_after < window.flat_by:
        raise AppError("Times must be in order: no entries before < no entries after < flat by.")
    if values.get("min_order_inr", 0) > values.get("max_order_inr", float("inf")):
        raise AppError("The minimum order cannot exceed the maximum order.")
    row = settings_row(db, user)
    if row.id is None:
        db.add(row)
    for key, value in values.items():
        if key == "blocked_symbols":
            value = sorted({universe.bare_symbol(s) for s in value if s.strip()})
        setattr(row, key, value)
    db.commit()
    return rules.RiskSettings.from_row(row)


# ---------------------------------------------------------------- serialisation

def trade_dict(row: models.PaperTrade) -> Dict[str, Any]:
    return {
        "id": row.id, "symbol": row.symbol, "exchange": "NSE", "currency": "INR", "quantity": row.quantity,
        "entry_price": row.entry_price, "stop_price": row.stop_price, "target_price": row.target_price,
        "setup": row.setup, "level": row.level, "status": row.status, "exit_price": row.exit_price,
        "exit_reason": row.exit_reason, "range_minutes": row.range_minutes, "interval": row.interval,
        "target_r": row.target_r, "stop_rule": row.stop_rule, "stop_pct": row.stop_pct, "atr_k": row.atr_k,
        "realized_pnl_inr": row.realized_pnl_inr, "r_multiple": row.r_multiple,
        "max_loss_inr": row.max_loss_inr if row.max_loss_inr is not None else
        round((row.entry_price - row.stop_price) * row.quantity, 2),
        "tm_verdict": row.tm_verdict, "notes": row.notes or "", "tags": row.tags or [],
        "created_at": to_iso_utc(row.created_at), "opened_at": to_iso_utc(row.opened_at),
        "closed_at": to_iso_utc(row.closed_at),
    }


# ---------------------------------------------------------------- analysis

def analyze_setup(symbol: str, settings: rules.RiskSettings, *, setup: str = "orb", level: Optional[float] = None,
                  range_minutes: int = 15, interval: str = "5m", stop_rule: str = "or_mid", stop_pct: float = 1.0,
                  stop_price: Optional[float] = None, atr_k: float = 1.0, target_r: float = 2.0,
                  now: Optional[datetime] = None) -> Dict[str, Any]:
    clean = universe.normalize_symbol(symbol)
    try:
        frame = data_provider.intraday(clean, period="5d", interval=interval)
    except ValueError as exc:
        raise AppError(str(exc), status_code=404, code="not_found")
    except Exception as exc:
        log.info("intraday fetch failed for %s: %s", clean, type(exc).__name__)
        raise UpstreamError()
    result = setups.evaluate_intraday_setup(
        frame, now or calendar.now_ist(), symbol=clean, setup=setup, level=level, range_minutes=range_minutes,
        interval=interval, stop_rule=stop_rule, stop_pct=stop_pct, stop_price=stop_price, atr_k=atr_k,
        target_r=target_r, min_volume_x=settings.min_volume_x, window=settings.window())
    result["name"] = universe.company_name(clean)
    result["source"] = data_provider.DATA_SOURCE
    return result


def fresh_price(setup_result: Dict[str, Any], now: Optional[datetime] = None) -> Optional[float]:
    """The latest completed bar's close if it is under 15 minutes old."""
    as_of, price = setup_result.get("as_of"), setup_result.get("current_price")
    if not as_of or not price:
        return None
    bar_start = datetime.fromisoformat(as_of)
    age = (calendar.as_ist(now or calendar.now_ist()) - bar_start).total_seconds()
    return float(price) if age <= rules.FRESH_QUOTE_SECONDS + 300 else None


# ---------------------------------------------------------------- book state + risk

def _ist_day_bounds_utc(at: datetime):
    start_ist = calendar.as_ist(at).replace(hour=0, minute=0, second=0, microsecond=0)
    start = start_ist.astimezone(UTC).replace(tzinfo=None)
    return start, start + timedelta(days=1)


def book_state(db: Session, user: models.User, at: datetime, exclude_trade_id: Optional[int] = None) -> rules.BookState:
    start, end = _ist_day_bounds_utc(at)
    trades = db.query(models.PaperTrade).filter_by(user_id=user.id)
    open_rows = trades.filter_by(status="OPEN").all()
    pending = [r for r in trades.filter_by(status="PENDING").all() if r.id != exclude_trade_id]
    entries_today = [r for r in trades.filter(models.PaperTrade.opened_at >= start,
                                              models.PaperTrade.opened_at < end).all()
                     if r.status in ("OPEN", "CLOSED")]
    orders_today = [r for r in trades.filter(models.PaperTrade.created_at >= start,
                                             models.PaperTrade.created_at < end).all() if r.id != exclude_trade_id]
    per_symbol: Dict[str, float] = {}
    for r in open_rows:
        per_symbol[r.symbol] = per_symbol.get(r.symbol, 0.0) + r.entry_price * r.quantity
    return rules.BookState(
        open_notional=sum(r.entry_price * r.quantity for r in open_rows),
        open_symbols=[r.symbol for r in open_rows],
        pending_symbols=[r.symbol for r in pending],
        entries_today=len(entries_today),
        orders_today=len(orders_today),
        entry_max_losses_today=sum((r.max_loss_inr if r.max_loss_inr is not None
                                    else (r.entry_price - r.stop_price) * r.quantity) for r in entries_today),
        symbol_open_notional=per_symbol,
    )


def _regime_label() -> Optional[str]:
    try:
        return current_market_regime().get("market_regime")
    except Exception:
        return None


def size(db: Session, user: models.User, symbol: str, entry: float, stop: float, target: float,
         fresh: Optional[float] = None) -> Dict[str, Any]:
    settings = risk_settings(db, user)
    book = book_state(db, user, calendar.now_ist())
    return rules.size_position(entry, stop, target, settings, open_notional=book.open_notional,
                               fresh_price=fresh, symbol=symbol)


def check(db: Session, user: models.User, order: rules.Order, at: Optional[datetime] = None,
          exclude_trade_id: Optional[int] = None, count_new_order: bool = True) -> Dict[str, Any]:
    at = at or calendar.now_ist()
    settings = risk_settings(db, user)
    book = book_state(db, user, at, exclude_trade_id)
    return rules.risk_check(order, settings, book, at, regime=_regime_label(), count_new_order=count_new_order)


def _verify_setup(order: rules.Order, setup_result: Dict[str, Any]) -> None:
    """Stale-price protection: entries need a current, actionable trigger near the plan entry."""
    if setup_result.get("status") != "TRIGGERED" or not setup_result.get("actionable"):
        raise AppError("A paper entry needs a current-session trigger inside the entry window. "
                       f"Current state: {setup_result.get('status')}. {setup_result.get('message', '')}",
                       status_code=409, code="setup_not_actionable")
    reference = float(setup_result["entry_price"])
    if abs(order.entry - reference) / reference > 0.01:
        raise AppError("The entry is more than 1% away from the latest trigger bar; analyze again.",
                       status_code=409, code="stale_entry")


def verify_fresh_entry(order: rules.Order, settings: rules.RiskSettings, now: Optional[datetime] = None) -> float:
    """For agent ideas: the latest completed 5-minute close must be fresh and within 1% of the entry,
    inside the entry window. Returns that price."""
    now = calendar.as_ist(now or calendar.now_ist())
    if not rules.entry_window_state(now, settings.window())["allowed"]:
        raise AppError("Outside the entry window for new paper entries.", status_code=409, code="setup_not_actionable")
    try:
        frame = data_provider.intraday(order.symbol, period="1d", interval="5m")
    except Exception:
        raise UpstreamError()
    _, bars, is_today = setups.completed_session_bars(frame, now, 5)
    if not is_today or bars.empty:
        raise AppError("No current-session price for this stock.", status_code=409, code="setup_not_actionable")
    price = float(bars.Close.iloc[-1])
    if abs(order.entry - price) / price > 0.01:
        raise AppError(f"The price (₹{price:.2f}) is more than 1% away from the idea's entry; the moment has passed.",
                       status_code=409, code="stale_entry")
    return price


# ---------------------------------------------------------------- lifecycle

def create_order(db: Session, user: models.User, *, symbol: str, quantity: int, entry: float, stop: float,
                 target: float, setup: str, level: Optional[float], range_minutes: int, interval: str,
                 stop_rule: str, stop_pct: float, atr_k: Optional[float], target_r: float,
                 tm_verdict: Optional[dict] = None, notes: str = "") -> Dict[str, Any]:
    clean = universe.normalize_symbol(symbol)
    settings = risk_settings(db, user)
    analysis = analyze_setup(clean, settings, setup=setup, level=level, range_minutes=range_minutes,
                             interval=interval, stop_rule=stop_rule, stop_pct=stop_pct, atr_k=atr_k or 1.0,
                             stop_price=stop if stop_rule == "price" else None, target_r=target_r)
    order = rules.Order(clean, quantity, entry, stop, target)
    _verify_setup(order, analysis)
    verdict = check(db, user, order)
    if verdict["verdict"] != "PASS":
        raise AppError("Risk gate blocked this order: " + " ".join(b["message"] for b in verdict["blocks"]),
                       status_code=422, code="risk_blocked")
    row = models.PaperTrade(user_id=user.id, symbol=clean, quantity=quantity, entry_price=order.entry,
                            stop_price=order.stop, target_price=order.target, status="PENDING", setup=setup,
                            level=level, range_minutes=range_minutes, target_r=target_r, stop_rule=stop_rule,
                            stop_pct=stop_pct, atr_k=atr_k, interval=interval,
                            risk_fingerprint=verdict["fingerprint"], risk_inr=order.entry - order.stop,
                            max_loss_inr=verdict["max_loss"], tm_verdict=tm_verdict, notes=notes)
    db.add(row)
    db.commit()
    db.refresh(row)
    return {"paper_only": True, "risk": verdict, "trade": trade_dict(row),
            "message": "Paper order passed the risk gate. Review and approve it to open the simulated position."}


def approve_order(db: Session, user: models.User, trade_id: int) -> Dict[str, Any]:
    row = db.query(models.PaperTrade).filter_by(id=trade_id, user_id=user.id, status="PENDING").first()
    if row is None:
        raise AppError("Pending paper order not found", status_code=404, code="not_found")
    order = rules.Order(row.symbol, row.quantity, row.entry_price, row.stop_price, row.target_price, row.id)
    settings = risk_settings(db, user)
    if row.setup == "agent":
        verify_fresh_entry(order, settings)
    else:
        analysis = analyze_setup(row.symbol, settings, setup=row.setup, level=row.level,
                                 range_minutes=row.range_minutes, interval=row.interval, stop_rule=row.stop_rule,
                                 stop_pct=row.stop_pct, atr_k=row.atr_k or 1.0,
                                 stop_price=row.stop_price if row.stop_rule == "price" else None,
                                 target_r=row.target_r)
        _verify_setup(order, analysis)
    verdict = check(db, user, order, exclude_trade_id=row.id, count_new_order=False)
    if verdict["verdict"] != "PASS":
        raise AppError("Risk gate blocked approval: " + " ".join(b["message"] for b in verdict["blocks"]),
                       status_code=422, code="risk_blocked")
    if verdict["fingerprint"] != row.risk_fingerprint:
        raise AppError("This order was checked on another day or changed since; create it again.",
                       status_code=409, code="fingerprint_mismatch")
    row.status = "OPEN"
    row.opened_at = utcnow()
    create_plan_alerts(db, row, settings.flat_by)
    db.commit()
    db.refresh(row)
    return {"paper_only": True, "risk": verdict, "trade": trade_dict(row),
            "message": "Paper position opened with stop, target and flat-by alerts. No broker order was sent."}


def create_order_from_idea(db: Session, user: models.User, idea: models.TradeIdea) -> Dict[str, Any]:
    """A pending paper order for an agent idea: sized to the user's risk, checked by the risk gate."""
    if idea.status not in ("WATCHING", "ACTIVE"):
        raise AppError(f"This idea is {idea.status.lower()}; it can no longer be entered.", status_code=409,
                       code="idea_closed")
    if idea.session_date != calendar.now_ist().date().isoformat():
        raise AppError("Ideas can only be paper traded on their own day.", status_code=409, code="idea_closed")
    settings = risk_settings(db, user)
    sizing = size(db, user, idea.symbol, idea.entry, idea.stop, idea.target1)
    quantity = int(sizing.get("shares") or 0)
    if quantity <= 0:
        raise AppError("Your risk settings allow 0 shares for this idea: " + " ".join(sizing.get("reasons", [])),
                       status_code=422, code="risk_blocked")
    order = rules.Order(idea.symbol, quantity, idea.entry, idea.stop, idea.target1)
    verify_fresh_entry(order, settings)
    verdict = check(db, user, order)
    if verdict["verdict"] != "PASS":
        raise AppError("Risk gate blocked this order: " + " ".join(b["message"] for b in verdict["blocks"]),
                       status_code=422, code="risk_blocked")
    risk = idea.entry - idea.stop
    row = models.PaperTrade(user_id=user.id, symbol=idea.symbol, quantity=quantity, entry_price=idea.entry,
                            stop_price=idea.stop, target_price=idea.target1, status="PENDING", setup="agent",
                            level=idea.entry, range_minutes=15, stop_rule="price", stop_pct=round(risk / idea.entry * 100, 3),
                            target_r=round((idea.target1 - idea.entry) / risk, 2) if risk > 0 else 1.0,
                            interval="5m", risk_fingerprint=verdict["fingerprint"], risk_inr=risk,
                            max_loss_inr=verdict["max_loss"], tm_verdict=(idea.evidence or {}).get("time_machine"),
                            notes=f"Agent idea #{idea.id}: {idea.headline}", tags=["agent"])
    db.add(row)
    db.commit()
    db.refresh(row)
    return {"paper_only": True, "risk": verdict, "sizing": sizing, "trade": trade_dict(row),
            "message": "Paper order sized to your risk settings and passed the risk gate. Approve it in the "
                       "Planner to open the simulated position."}


def cancel_order(db: Session, user: models.User, trade_id: int) -> Dict[str, Any]:
    row = db.query(models.PaperTrade).filter_by(id=trade_id, user_id=user.id, status="PENDING").first()
    if row is None:
        raise AppError("Pending paper order not found", status_code=404, code="not_found")
    row.status = "CANCELLED"
    row.closed_at = utcnow()
    db.commit()
    return {"cancelled": True}


def _close(db: Session, row: models.PaperTrade, price: float, reason: str) -> Optional[Dict[str, Any]]:
    exit_price = round(price, 2)
    pnl = round((exit_price - row.entry_price) * row.quantity, 2)
    changed = db.query(models.PaperTrade).filter_by(id=row.id, status="OPEN").update(
        {"status": "CLOSED", "exit_price": exit_price, "exit_reason": reason, "realized_pnl_inr": pnl,
         "r_multiple": trade_r(row.entry_price, row.stop_price, exit_price), "closed_at": utcnow()},
        synchronize_session=False)
    if not changed:
        return None
    deactivate_plan_alerts(db, row.id)
    return {"id": row.id, "symbol": row.symbol, "reason": reason, "exit_price": exit_price, "realized_pnl_inr": pnl}


def close_trade(db: Session, user: models.User, trade_id: int) -> Dict[str, Any]:
    row = db.query(models.PaperTrade).filter_by(id=trade_id, user_id=user.id, status="OPEN").first()
    if row is None:
        raise AppError("Open paper position not found", status_code=404, code="not_found")
    price = float(data_provider.quote(row.symbol).get("current_price") or 0)
    if price <= 0:
        raise UpstreamError("Could not get a valid quote to close the paper position.")
    _close(db, row, price, "MANUAL")
    db.commit()
    db.refresh(row)
    return {"paper_only": True, "trade": trade_dict(row), "message": "Paper position closed at the latest quote."}


def monitor(db: Session, rows: List[models.PaperTrade]) -> Dict[str, Any]:
    """Fill stops (at the stop, or worse on a gap) and targets from the latest quotes."""
    quotes = data_provider.quotes([r.symbol for r in rows]) if rows else {}
    closed, errors = [], []
    for row in rows:
        price = float((quotes.get(row.symbol) or {}).get("current_price") or 0)
        if price <= 0:
            errors.append({"symbol": row.symbol, "error": "No valid quote"})
            continue
        result = None
        if price <= row.stop_price:
            result = _close(db, row, min(price, row.stop_price), "STOP")
        elif price >= row.target_price:
            result = _close(db, row, row.target_price, "TARGET")
        if result:
            closed.append(result)
            notify(db, row.user_id, f"Paper {row.symbol} closed at {result['reason'].lower()}",
                   f"Exit ₹{result['exit_price']}, P&L ₹{result['realized_pnl_inr']}.", kind="trade",
                   symbol=row.symbol, link="/trade/journal")
    db.commit()
    return {"paper_only": True, "monitored": len(rows), "closed": closed, "errors": errors, "warning": PAPER_WARNING}


def monitor_all(db: Session) -> Dict[str, Any]:
    return monitor(db, db.query(models.PaperTrade).filter_by(status="OPEN").all())


def square_off(db: Session, now: Optional[datetime] = None) -> Dict[str, Any]:
    """Close every OPEN paper position at the last price (exit reason FLAT_BY) and cancel stale
    PENDING orders. Safe to run late: it catches up positions left open from earlier sessions."""
    now = calendar.as_ist(now or calendar.now_ist())
    open_rows = db.query(models.PaperTrade).filter_by(status="OPEN").all()
    due = []
    for row in open_rows:
        opened = (row.opened_at or row.created_at).replace(tzinfo=UTC).astimezone(IST)
        stored = db.query(models.TradingSettings).filter_by(user_id=row.user_id).first()
        settings = rules.RiskSettings.from_row(stored) if stored else rules.RiskSettings()
        flat = rules.session_window(opened.date(), settings.window())
        flat_at = datetime.combine(opened.date(), flat.flat_by if flat else calendar.DEFAULT_CLOSE, tzinfo=IST)
        if now >= flat_at:
            due.append(row)
    quotes = data_provider.quotes([r.symbol for r in due]) if due else {}
    closed, errors = [], []
    for row in due:
        price = float((quotes.get(row.symbol) or {}).get("current_price") or 0)
        if price <= 0:
            errors.append({"symbol": row.symbol, "error": "No valid quote"})
            continue
        result = _close(db, row, price, "FLAT_BY")
        if result:
            closed.append(result)
            notify(db, row.user_id, f"Paper {row.symbol} squared off at flat-by",
                   f"Exit ₹{result['exit_price']}, P&L ₹{result['realized_pnl_inr']}.", kind="trade",
                   symbol=row.symbol, link="/trade/journal")
    start, _ = _ist_day_bounds_utc(now)
    stale = db.query(models.PaperTrade).filter(models.PaperTrade.status == "PENDING",
                                               models.PaperTrade.created_at < start).all()
    for row in stale:
        row.status, row.closed_at = "CANCELLED", utcnow()
    db.commit()
    return {"closed": closed, "errors": errors, "expired_pending": len(stale)}


# ---------------------------------------------------------------- time machine

def run_time_machine(symbol: str, *, entry: float, stop: float, target: float, entry_time: Optional[str],
                     settings: rules.RiskSettings, range_minutes: int = 15, stop_rule: str = "or_mid",
                     target_r: float = 2.0, stop_pct: float = 1.0, atr_k: float = 1.0) -> Dict[str, Any]:
    clean = universe.normalize_symbol(symbol)
    try:
        frame = data_provider.intraday(clean, period="60d", interval="5m")
    except ValueError as exc:
        raise AppError(str(exc), status_code=404, code="not_found")
    except Exception:
        raise UpstreamError()
    now = calendar.now_ist()
    if entry_time:
        when = calendar.as_ist(datetime.fromisoformat(entry_time))
    else:
        when = now.replace(second=0, microsecond=0)
    plan_day = when.date() if when.date() <= now.date() else now.date()
    window = rules.session_window(plan_day, settings.window()) or settings.window()
    # Entry bar = the bar that just completed at `when`.
    minute = max(when.hour * 60 + when.minute - 5, 9 * 60 + 15)
    entry_at = datetime.combine(plan_day, datetime.min.time(), tzinfo=IST) + timedelta(minutes=minute)
    try:
        result = timemachine.run(frame, entry=entry, stop=stop, target=target, entry_time=entry_at,
                                 flat_by=window.flat_by, range_minutes=range_minutes, stop_rule=stop_rule,
                                 target_r=target_r, stop_pct=stop_pct, atr_k=atr_k)
    except timemachine.TimeMachineError as exc:
        raise AppError(str(exc), status_code=422, code="time_machine")
    result["symbol"] = clean
    result["snapshot"] = timemachine.verdict_snapshot(result)
    return result


# ---------------------------------------------------------------- journal

def journal(db: Session, user: models.User) -> Dict[str, Any]:
    rows = db.query(models.PaperTrade).filter_by(user_id=user.id, status="CLOSED").order_by(
        models.PaperTrade.closed_at).all()
    items = []
    for r in rows:
        opened = (r.opened_at or r.created_at)
        hour = opened.replace(tzinfo=UTC).astimezone(IST).hour if opened else None
        items.append({**trade_dict(r), "r_multiple": r.r_multiple if r.r_multiple is not None
                      else trade_r(r.entry_price, r.stop_price, r.exit_price),
                      "entry_hour": f"{hour:02d}:00" if hour is not None else None})
    return {"stats": journal_stats(items), "trades": list(reversed(items))}


def update_journal_entry(db: Session, user: models.User, trade_id: int, notes: Optional[str],
                         tags: Optional[List[str]]) -> Dict[str, Any]:
    row = db.query(models.PaperTrade).filter_by(id=trade_id, user_id=user.id).first()
    if row is None:
        raise AppError("Paper trade not found", status_code=404, code="not_found")
    if notes is not None:
        row.notes = notes[:4000]
    if tags is not None:
        row.tags = sorted({t.strip().lower()[:32] for t in tags if t.strip()})[:12]
    db.commit()
    return trade_dict(row)


# ---------------------------------------------------------------- watched setups

def watch_setup(db: Session, user: models.User, symbol: str, setup: str, level: Optional[float],
                range_minutes: int) -> models.WatchedSetup:
    clean = universe.normalize_symbol(symbol)
    today = calendar.now_ist().date().isoformat()
    row = db.query(models.WatchedSetup).filter_by(user_id=user.id, symbol=clean, session_date=today,
                                                  status="WATCHING").first()
    if row is None:
        row = models.WatchedSetup(user_id=user.id, symbol=clean, session_date=today)
        db.add(row)
    row.setup, row.level, row.range_minutes = setup, level, range_minutes
    db.commit()
    db.refresh(row)
    return row


def check_watched_setups(db: Session, now: Optional[datetime] = None) -> Dict[str, Any]:
    now = calendar.as_ist(now or calendar.now_ist())
    today = now.date().isoformat()
    rows = db.query(models.WatchedSetup).filter_by(status="WATCHING").all()
    fired, expired = 0, 0
    for row in rows:
        if row.session_date != today:
            row.status = "EXPIRED"
            expired += 1
            continue
        user = db.get(models.User, row.user_id)
        settings = risk_settings(db, user)
        try:
            result = analyze_setup(row.symbol, settings, setup=row.setup, level=row.level,
                                   range_minutes=row.range_minutes, now=now)
        except AppError:
            continue
        row.last_state = result["status"]
        if result["status"] == "TRIGGERED":
            row.status, row.triggered_at = "TRIGGERED", utcnow()
            fired += 1
            notify(db, row.user_id, f"{row.symbol} triggered ({row.setup.upper()})",
                   f"Close ₹{result.get('entry_price')} above ₹{result.get('level')}. "
                   f"Plan: stop ₹{result.get('stop_price')}, target ₹{result.get('target_price')}.",
                   kind="trade", symbol=row.symbol, link=f"/trade/planner?symbol={row.symbol}")
        elif result["status"] == "EXPIRED":
            row.status = "EXPIRED"
            expired += 1
    db.commit()
    return {"watching": len(rows), "triggered": fired, "expired": expired}

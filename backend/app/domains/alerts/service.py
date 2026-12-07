"""Server-side alert evaluation.

Rule semantics (target_value):
- price_above / plan_target: price >= value        - price_below / plan_stop: price <= value
- pct_move: |day change %| >= value                - pnl_percent: holding P&L % reaches value
  (value >= 0: P&L >= value; value < 0: P&L <= value)
- time / plan_flat_by: IST minutes-of-day; fires once per trading day at or after that time
- opening_bell: fires once per trading day after the open

Non-rearming rules fire once and switch off. Rearming price rules fire again only after the
condition has been false at a later check; rearming time rules fire once per trading day.
"""
import logging
from datetime import datetime
from typing import Callable, Dict, Iterable, List, Optional

from sqlalchemy.orm import Session

import models
from app.core.timeutil import IST, UTC, utcnow
from app.domains.notifications.service import notify
from app.market import calendar, data_provider

log = logging.getLogger("stockpulse.alerts")

PRICE_TYPES = {"price_above", "price_below", "pct_move", "pnl_percent", "plan_stop", "plan_target"}
TIME_TYPES = {"time", "opening_bell", "plan_flat_by"}
LABELS = {
    "price_above": "rose above", "price_below": "fell below", "pct_move": "moved", "pnl_percent": "P&L reached",
    "plan_stop": "hit the plan stop", "plan_target": "hit the plan target", "time": "time alert",
    "opening_bell": "market opened", "plan_flat_by": "flat-by time reached",
}


def minutes_label(minutes: float) -> str:
    m = int(minutes)
    return f"{m // 60:02d}:{m % 60:02d}"


def _ist(dt_utc_naive: Optional[datetime]) -> Optional[datetime]:
    return dt_utc_naive.replace(tzinfo=UTC).astimezone(IST) if dt_utc_naive else None


def price_condition(rule: models.AlertRule, quote: dict, holding: Optional[models.PortfolioHolding]) -> Optional[bool]:
    price = float(quote.get("current_price") or 0)
    if price <= 0:
        return None
    t = rule.alert_type
    if t in ("price_above", "plan_target"):
        return price >= rule.target_value
    if t in ("price_below", "plan_stop"):
        return price <= rule.target_value
    if t == "pct_move":
        change = quote.get("change_percent")
        return change is not None and abs(float(change)) >= abs(rule.target_value)
    if t == "pnl_percent":
        if not holding or not holding.buy_price:
            return None
        pnl = (price - holding.buy_price) / holding.buy_price * 100
        return pnl >= rule.target_value if rule.target_value >= 0 else pnl <= rule.target_value
    return None


def time_condition(rule: models.AlertRule, now_ist: datetime) -> bool:
    bounds = calendar.session_bounds(now_ist.date())
    if not bounds:
        return False
    last = _ist(rule.triggered_at)
    if last and last.date() == now_ist.date():
        return False  # already fired today
    minute_of_day = now_ist.hour * 60 + now_ist.minute
    if rule.alert_type == "opening_bell":
        open_minute = bounds.open.hour * 60 + bounds.open.minute
        close_minute = bounds.close.hour * 60 + bounds.close.minute
        return open_minute <= minute_of_day < close_minute
    return minute_of_day >= int(rule.target_value)


def _message(rule: models.AlertRule, quote: Optional[dict]) -> tuple:
    label = LABELS.get(rule.alert_type, rule.alert_type)
    symbol = rule.symbol or "Market"
    price = quote.get("current_price") if quote else None
    if rule.alert_type in TIME_TYPES:
        when = minutes_label(rule.target_value) if rule.alert_type != "opening_bell" else "09:15"
        title = f"{symbol}: {label}" if rule.symbol else f"⏰ {label}"
        body = f"{label.capitalize()} at {when} IST." + (f" {rule.note}" if rule.note else "")
    elif rule.alert_type == "pct_move":
        title = f"{symbol} moved {quote.get('change_percent')}% today"
        body = f"Price ₹{price}. Alert threshold ±{abs(rule.target_value)}%."
    elif rule.alert_type == "pnl_percent":
        title = f"{symbol} {label} {rule.target_value}%"
        body = f"Price ₹{price}."
    else:
        title = f"{symbol} {label} ₹{rule.target_value}"
        body = f"Last price ₹{price}." + (f" {rule.note}" if rule.note else "")
    return title, body


def evaluate_rules(db: Session, rules: List[models.AlertRule], now_ist: Optional[datetime] = None,
                   quote_fn: Callable[[Iterable[str]], Dict[str, dict]] = data_provider.quotes) -> dict:
    """Evaluate the given active rules, fire notifications, and persist state. Caller commits."""
    now_ist = calendar.as_ist(now_ist or calendar.now_ist())
    symbols = sorted({r.symbol for r in rules if r.alert_type in PRICE_TYPES and r.symbol})
    quotes = quote_fn(symbols) if symbols else {}
    holdings = {}
    for user_id in {r.user_id for r in rules if r.alert_type == "pnl_percent"}:
        for h in db.query(models.PortfolioHolding).filter_by(user_id=user_id).all():
            holdings[(user_id, h.symbol)] = h
    checked, triggered, errors = 0, [], []
    for rule in rules:
        quote = quotes.get(rule.symbol) if rule.alert_type in PRICE_TYPES else None
        if rule.alert_type in PRICE_TYPES:
            condition = price_condition(rule, quote or {}, holdings.get((rule.user_id, rule.symbol)))
            if condition is None:
                errors.append({"id": rule.id, "symbol": rule.symbol, "error": "No valid live price"})
                continue
            rule.last_price = float(quote.get("current_price") or 0)
        elif rule.alert_type in TIME_TYPES:
            condition = time_condition(rule, now_ist)
        else:
            continue
        rule.last_checked_at = utcnow()
        checked += 1
        if rule.alert_type in PRICE_TYPES and rule.rearm:
            if not condition:
                rule.triggered_at = None  # re-armed once the condition clears
                continue
            if rule.triggered_at is not None:
                continue
        if not condition:
            continue
        rule.triggered_at = utcnow()
        if not rule.rearm:
            rule.active = False
        title, body = _message(rule, quote)
        kind = "trade" if rule.alert_type.startswith("plan_") else "alert"
        link = f"/stock/{rule.symbol}" if rule.symbol else "/alerts"
        if rule.source.startswith("plan:"):
            link = "/trade/planner"
        notify(db, rule.user_id, title, body, kind=kind, symbol=rule.symbol or None, link=link)
        triggered.append({"id": rule.id, "symbol": rule.symbol, "type": rule.alert_type, "target": rule.target_value,
                          "price": rule.last_price, "title": title})
    return {"checked": checked, "triggered": triggered, "errors": errors}


def evaluate_all_active(db: Session, now_ist: Optional[datetime] = None) -> dict:
    rules = db.query(models.AlertRule).filter_by(active=True).all()
    result = evaluate_rules(db, rules, now_ist)
    db.commit()
    return result


def deactivate_plan_alerts(db: Session, trade_id: int) -> None:
    db.query(models.AlertRule).filter_by(source=f"plan:{trade_id}", active=True).update(
        {"active": False}, synchronize_session=False)


def create_plan_alerts(db: Session, trade: models.PaperTrade, flat_by: str) -> None:
    """Stop, target and flat-by alerts for an approved paper trade (the skill's --from-plan)."""
    source = f"plan:{trade.id}"
    flat = calendar.parse_hhmm(flat_by)
    db.add_all([
        models.AlertRule(user_id=trade.user_id, symbol=trade.symbol, alert_type="plan_stop",
                         target_value=trade.stop_price, source=source, note=f"Paper trade #{trade.id}"),
        models.AlertRule(user_id=trade.user_id, symbol=trade.symbol, alert_type="plan_target",
                         target_value=trade.target_price, source=source, note=f"Paper trade #{trade.id}"),
        models.AlertRule(user_id=trade.user_id, symbol=trade.symbol, alert_type="plan_flat_by",
                         target_value=flat.hour * 60 + flat.minute, source=source,
                         note=f"Square off paper trade #{trade.id}"),
    ])

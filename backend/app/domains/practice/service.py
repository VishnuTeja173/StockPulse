"""Practice account: ₹1,00,000 of virtual money, traded like a real NSE cash account.

What behaves like a real broker account:
- MARKET orders fill at the last traded price while the market is open; placed while it is closed they
  become after-market orders (AMO) that fill at the next session's opening price.
- LIMIT orders fill when the price trades through the limit (at the limit, or better on a gap).
- SL (stop-loss market) orders trigger when the price touches the trigger; a BUY trigger must be above
  the last price and a SELL trigger below it, as at a real broker.
- A BUY can carry a stop-loss and a target: when it fills, both exit orders are placed together and the
  first to fill cancels the other.
- Cash is checked before every BUY and held back while the order is open; you cannot sell more than you
  hold (no short selling).
- INTRADAY positions are squared off at 15:20; open orders expire at the end of their day.
- Every fill pays the usual charges (Zerodha-style rates): brokerage, STT, exchange, SEBI, stamp duty,
  GST, and DP charges when delivery shares are sold.

Not modelled: margin/leverage (positions are fully paid), T+1 settlement, short selling, partial fills.
Prices come from Yahoo Finance and may be a few minutes late.
"""
import logging
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

import pandas as pd
from sqlalchemy.orm import Session

import models
from app.core.errors import AppError
from app.core.timeutil import IST, to_iso_utc, utcnow
from app.domains.notifications.service import notify
from app.domains.trading import rules
from app.market import calendar, data_provider, universe

log = logging.getLogger("stockpulse.practice")

STARTING_CASH = 100000.0
SQUARE_OFF = (15, 20)
OPEN_STATES = ("OPEN",)


# ---------------------------------------------------------------- charges

def charges(side: str, product: str, price: float, quantity: int) -> Dict[str, float]:
    """Charges on one executed order (NSE equity, discount-broker rates)."""
    turnover = price * quantity
    intraday = product == "INTRADAY"
    brokerage = min(20.0, turnover * 0.0003) if intraday else 0.0
    if intraday:
        stt = turnover * 0.00025 if side == "SELL" else 0.0
    else:
        stt = turnover * 0.001
    exchange = turnover * 0.0000297
    sebi = turnover * 0.000001
    stamp = (turnover * (0.00003 if intraday else 0.00015)) if side == "BUY" else 0.0
    gst = 0.18 * (brokerage + exchange + sebi)
    dp = 15.93 if (side == "SELL" and not intraday) else 0.0
    parts = {"brokerage": brokerage, "stt": stt, "exchange": exchange, "sebi": sebi, "stamp_duty": stamp,
             "gst": gst, "dp": dp}
    out = {k: round(v, 2) for k, v in parts.items()}
    out["total"] = round(sum(parts.values()), 2)
    return out


# ---------------------------------------------------------------- prices and sessions

def ltp(symbol: str) -> float:
    """Last traded price (1-minute bar while the market is open, else the latest close)."""
    try:
        bars = data_provider.intraday(symbol, period="1d", interval="1m")
        if not bars.empty:
            return round(float(bars["Close"].iloc[-1]), 2)
    except Exception:  # noqa: BLE001
        pass
    quote = data_provider.quote(symbol)
    if not quote.get("current_price"):
        raise AppError(f"No price available for {symbol}", 422, "no_price")
    return float(quote["current_price"])


def _session_for(now: datetime):
    """(session_date, is_amo) for an order placed at `now`."""
    now = calendar.as_ist(now)
    if calendar.is_market_open(now):
        return now.date(), False
    if calendar.is_trading_day(now.date()) and now.time() < calendar.DEFAULT_OPEN:
        return now.date(), True
    return calendar.next_trading_day(now.date()), True


# ---------------------------------------------------------------- account

def account(db: Session, user: models.User) -> models.PracticeAccount:
    row = db.query(models.PracticeAccount).filter_by(user_id=user.id).first()
    if row is None:
        row = models.PracticeAccount(user_id=user.id, starting_cash=STARTING_CASH, cash=STARTING_CASH)
        db.add(row)
        db.commit()
    return row


def _open_orders(db: Session, user_id: int) -> List[models.PracticeOrder]:
    return (db.query(models.PracticeOrder).filter(models.PracticeOrder.user_id == user_id,
                                                  models.PracticeOrder.status == "OPEN")
            .order_by(models.PracticeOrder.created_at).all())


def available_cash(db: Session, acct: models.PracticeAccount) -> float:
    held = sum(o.reserved_cash or 0 for o in _open_orders(db, acct.user_id) if o.side == "BUY")
    return round(acct.cash - held, 2)


def _position(db: Session, user_id: int, symbol: str, product: str, create: bool = False):
    row = db.query(models.PracticePosition).filter_by(user_id=user_id, symbol=symbol, product=product).first()
    if row is None and create:
        row = models.PracticePosition(user_id=user_id, symbol=symbol, product=product, quantity=0, avg_price=0.0)
        db.add(row)
        db.flush()
    return row


def _sell_reserved(db: Session, user_id: int, symbol: str, product: str, exclude_group: Optional[str] = None) -> int:
    groups, total = set(), 0
    for o in _open_orders(db, user_id):
        if o.side != "SELL" or o.symbol != symbol or o.product != product:
            continue
        if o.oco_group:
            if o.oco_group in groups or o.oco_group == exclude_group:
                continue
            groups.add(o.oco_group)
        total += o.quantity
    return total


# ---------------------------------------------------------------- placing orders

def _clean(value: Optional[float]) -> Optional[float]:
    return rules.round_tick(float(value)) if value else None


def place_order(db: Session, user: models.User, *, symbol: str, side: str, product: str, order_type: str,
                quantity: int, price: Optional[float] = None, trigger_price: Optional[float] = None,
                stop_loss: Optional[float] = None, target: Optional[float] = None, source: str = "manual",
                idea_id: Optional[int] = None, parent_id: Optional[int] = None, oco_group: Optional[str] = None,
                now: Optional[datetime] = None) -> models.PracticeOrder:
    now = calendar.as_ist(now or calendar.now_ist())
    symbol = universe.normalize_symbol(symbol)
    side, product, order_type = side.upper(), product.upper(), order_type.upper()
    if side not in ("BUY", "SELL") or product not in ("INTRADAY", "DELIVERY") or order_type not in ("MARKET", "LIMIT", "SL"):
        raise AppError("Unknown side, product or order type", 422, "invalid_order")
    if quantity < 1:
        raise AppError("Quantity must be at least 1", 422, "invalid_order")
    price, trigger_price = _clean(price), _clean(trigger_price)
    stop_loss, target = _clean(stop_loss), _clean(target)
    if order_type == "LIMIT" and not price:
        raise AppError("A limit order needs a price", 422, "invalid_order")
    if order_type == "SL" and not trigger_price:
        raise AppError("A stop-loss order needs a trigger price", 422, "invalid_order")
    session_date, is_amo = _session_for(now)
    if product == "INTRADAY" and side == "BUY" and not is_amo and (now.hour, now.minute) >= SQUARE_OFF:
        raise AppError("New intraday buys are closed after 15:20. Use DELIVERY or wait for the next session.",
                       422, "intraday_closed")
    last = ltp(symbol)
    if order_type == "SL" and not is_amo:
        if side == "BUY" and trigger_price <= last:
            raise AppError(f"A stop-loss BUY trigger must be above the last price ₹{last}", 422, "invalid_trigger")
        if side == "SELL" and trigger_price >= last:
            raise AppError(f"A stop-loss SELL trigger must be below the last price ₹{last}", 422, "invalid_trigger")
    ref = price or trigger_price or last
    if side == "BUY":
        if stop_loss and stop_loss >= ref:
            raise AppError("The stop-loss must be below the buy price", 422, "invalid_order")
        if target and target <= ref:
            raise AppError("The target must be above the buy price", 422, "invalid_order")
    acct = account(db, user)
    reserve = 0.0
    if side == "BUY":
        estimate = ref * quantity
        reserve = round(estimate * 1.002 + charges("BUY", product, ref, quantity)["total"], 2)
        free = available_cash(db, acct)
        if reserve > free:
            raise AppError(f"Not enough cash: this order needs about ₹{reserve:,.2f}, available ₹{free:,.2f}",
                           422, "insufficient_funds")
    else:
        pos = _position(db, user.id, symbol, product)
        held = pos.quantity if pos else 0
        free_qty = held - _sell_reserved(db, user.id, symbol, product, exclude_group=oco_group)
        if quantity > free_qty:
            raise AppError(f"You can sell at most {max(free_qty, 0)} {symbol} ({product.lower()}); short selling "
                           "is not allowed", 422, "insufficient_holdings")
    order = models.PracticeOrder(
        user_id=user.id, symbol=symbol, side=side, product=product, order_type=order_type, quantity=quantity,
        limit_price=price if order_type == "LIMIT" else None, trigger_price=trigger_price if order_type == "SL" else None,
        stop_loss=stop_loss if side == "BUY" else None, target=target if side == "BUY" else None,
        status="OPEN", session_date=session_date.isoformat(), is_amo=is_amo, reserved_cash=reserve,
        source=source, idea_id=idea_id, parent_id=parent_id, oco_group=oco_group)
    db.add(order)
    db.flush()
    if not is_amo:  # marketable now?
        fill = None
        if order_type == "MARKET":
            fill = last
        elif order_type == "LIMIT" and ((side == "BUY" and last <= price) or (side == "SELL" and last >= price)):
            fill = last
        if fill is not None:
            _fill(db, order, fill, now)
    db.commit()
    return order


# ---------------------------------------------------------------- fills

def _fill(db: Session, order: models.PracticeOrder, price: float, now: datetime) -> None:
    price = round(price, 2)
    acct = db.query(models.PracticeAccount).filter_by(user_id=order.user_id).one()
    cost = charges(order.side, order.product, price, order.quantity)
    pos = _position(db, order.user_id, order.symbol, order.product, create=True)
    value = price * order.quantity
    if order.side == "BUY":
        if value + cost["total"] > acct.cash + 0.01:
            order.status, order.reason = "REJECTED", "Not enough cash at the fill price"
            order.reserved_cash = 0.0
            return
        acct.cash = round(acct.cash - value - cost["total"], 2)
        total_qty = pos.quantity + order.quantity
        pos.avg_price = round((pos.avg_price * pos.quantity + value) / total_qty, 4)
        pos.quantity = total_qty
        if not pos.opened_at:
            pos.opened_at = utcnow()
    else:
        qty = min(order.quantity, pos.quantity)
        if qty <= 0:
            order.status, order.reason = "REJECTED", "No holdings left to sell"
            return
        if qty < order.quantity:
            order.quantity = qty
            value = price * qty
            cost = charges("SELL", order.product, price, qty)
        acct.cash = round(acct.cash + value - cost["total"], 2)
        order.realized_pnl = round((price - pos.avg_price) * qty, 2)
        pos.realized_pnl = round(pos.realized_pnl + order.realized_pnl, 2)
        pos.quantity -= qty
        if pos.quantity == 0:
            pos.avg_price, pos.opened_at = 0.0, None
    pos.charges = round(pos.charges + cost["total"], 2)
    order.status, order.fill_price, order.filled_at = "FILLED", price, utcnow()
    order.charges, order.reserved_cash = cost["total"], 0.0
    db.flush()
    if order.oco_group:
        for sibling in db.query(models.PracticeOrder).filter(models.PracticeOrder.oco_group == order.oco_group,
                                                             models.PracticeOrder.id != order.id,
                                                             models.PracticeOrder.status == "OPEN"):
            sibling.status, sibling.reason = "CANCELLED", "The other exit order filled"
    if order.side == "SELL" and order.source == "bracket" and order.order_type == "LIMIT" and order.parent_id:
        _stop_to_entry(db, order, now)
    if order.side == "BUY" and (order.stop_loss or order.target):
        group = uuid.uuid4().hex[:12]
        user = db.get(models.User, order.user_id)
        for kind, level in (("SL", order.stop_loss), ("LIMIT", order.target)):
            if not level:
                continue
            try:
                place_order(db, user, symbol=order.symbol, side="SELL", product=order.product, order_type=kind,
                            quantity=order.quantity, price=level if kind == "LIMIT" else None,
                            trigger_price=level if kind == "SL" else None, source="bracket",
                            parent_id=order.id, oco_group=group, now=now)
            except AppError as exc:  # e.g. price already through the stop: exit at market
                log.info("bracket leg for %s: %s", order.symbol, exc.message if hasattr(exc, "message") else exc)
                if kind == "SL":
                    place_order(db, user, symbol=order.symbol, side="SELL", product=order.product,
                                order_type="MARKET", quantity=order.quantity, source="bracket", parent_id=order.id,
                                now=now)
                    break
    verb = "Bought" if order.side == "BUY" else "Sold"
    pnl = f" P&L {order.realized_pnl:+,.2f}." if order.realized_pnl is not None else ""
    notify(db, order.user_id, f"Practice: {verb} {order.quantity} {order.symbol} at ₹{price:,.2f}",
           f"{order.product.title()} {order.order_type.lower()} order filled. Charges ₹{cost['total']:.2f}.{pnl}",
           kind="practice", symbol=order.symbol, link="/practice", push=False)


def _stop_to_entry(db: Session, target_leg: models.PracticeOrder, now: datetime) -> None:
    """Target 1 of an agent idea filled: move the stop on the idea's other half up to its entry price."""
    parent = db.get(models.PracticeOrder, target_leg.parent_id)
    if parent is None or parent.idea_id is None:
        return
    siblings = db.query(models.PracticeOrder).filter(models.PracticeOrder.user_id == parent.user_id,
                                                     models.PracticeOrder.idea_id == parent.idea_id,
                                                     models.PracticeOrder.side == "BUY",
                                                     models.PracticeOrder.id != parent.id).all()
    for buy in siblings:
        if not buy.fill_price:
            continue
        for leg in db.query(models.PracticeOrder).filter(models.PracticeOrder.parent_id == buy.id,
                                                         models.PracticeOrder.order_type == "SL",
                                                         models.PracticeOrder.status == "OPEN"):
            if leg.trigger_price < buy.fill_price:
                leg.trigger_price, leg.reason = buy.fill_price, "Stop moved to entry after target 1"
                # matched from now on: earlier bars below the entry must not trigger the moved stop
                leg.created_at = calendar.as_ist(now).astimezone(timezone.utc).replace(tzinfo=None)


def _utc_to_ist(naive_utc: datetime) -> datetime:
    return naive_utc.replace(tzinfo=timezone.utc).astimezone(IST)


def _bars_since(symbol: str, since: datetime, now: datetime) -> pd.DataFrame:
    bars = data_provider.intraday(symbol, period="1d", interval="1m")
    bars = bars[(bars.index.date == now.date()) & (bars.index + pd.Timedelta(minutes=1) <= now)]
    return bars[bars.index + pd.Timedelta(minutes=1) > since]


def match(db: Session, now: Optional[datetime] = None) -> Dict[str, Any]:
    """Fill open orders whose price conditions were met by the 1-minute bars since they were placed."""
    now = calendar.as_ist(now or calendar.now_ist())
    if not calendar.is_market_open(now):
        return {}
    today = now.date().isoformat()
    orders = (db.query(models.PracticeOrder).filter(models.PracticeOrder.status == "OPEN",
                                                    models.PracticeOrder.session_date <= today)
              .order_by(models.PracticeOrder.created_at).all())
    filled = 0
    for order in orders:
        if order.status != "OPEN":  # an OCO sibling filled earlier in this loop
            continue
        since = _utc_to_ist(order.created_at)
        if order.is_amo:
            since = calendar.as_ist(datetime.combine(now.date(), calendar.DEFAULT_OPEN))
        try:
            bars = _bars_since(order.symbol, since, now)
        except Exception as exc:  # noqa: BLE001
            log.info("no bars for %s: %s", order.symbol, exc)
            continue
        price = _trigger_price(order, bars)
        if price is not None:
            _fill(db, order, price, now)
            filled += 1
    db.commit()
    return {"filled": filled} if filled else {}


def _trigger_price(order: models.PracticeOrder, bars: pd.DataFrame) -> Optional[float]:
    for _, bar in bars.iterrows():
        o, h, low = float(bar.Open), float(bar.High), float(bar.Low)
        if order.order_type == "MARKET":
            return o
        if order.order_type == "LIMIT":
            if order.side == "BUY" and low <= order.limit_price:
                return min(order.limit_price, o)
            if order.side == "SELL" and h >= order.limit_price:
                return max(order.limit_price, o)
        if order.order_type == "SL":
            if order.side == "BUY" and h >= order.trigger_price:
                return max(order.trigger_price, o)
            if order.side == "SELL" and low <= order.trigger_price:
                return min(order.trigger_price, o)
    return None


# ---------------------------------------------------------------- cancel, exit, square-off, expiry

def cancel_order(db: Session, user: models.User, order_id: int, reason: str = "Cancelled by you") -> models.PracticeOrder:
    order = db.get(models.PracticeOrder, order_id)
    if order is None or order.user_id != user.id:
        raise AppError("Order not found", 404, "not_found")
    if order.status != "OPEN":
        raise AppError(f"This order is already {order.status.lower()}", 409, "not_open")
    order.status, order.reason, order.reserved_cash = "CANCELLED", reason, 0.0
    db.commit()
    return order


def exit_position(db: Session, user: models.User, symbol: str, product: str, quantity: Optional[int] = None,
                  source: str = "exit", now: Optional[datetime] = None) -> models.PracticeOrder:
    symbol = universe.normalize_symbol(symbol)
    pos = _position(db, user.id, symbol, product.upper())
    if pos is None or pos.quantity <= 0:
        raise AppError("No open position to exit", 404, "no_position")
    for o in _open_orders(db, user.id):  # the stop and target orders go first
        if o.side == "SELL" and o.symbol == symbol and o.product == pos.product:
            o.status, o.reason = "CANCELLED", "Position exited"
    db.flush()
    qty = min(quantity or pos.quantity, pos.quantity)
    return place_order(db, user, symbol=symbol, side="SELL", product=pos.product, order_type="MARKET",
                       quantity=qty, source=source, now=now)


def square_off(db: Session, now: Optional[datetime] = None) -> Dict[str, Any]:
    """15:20: close every INTRADAY position and cancel intraday orders, like a broker's auto square-off."""
    now = calendar.as_ist(now or calendar.now_ist())
    if not calendar.is_trading_day(now.date()):
        return {}
    closed = 0
    for o in db.query(models.PracticeOrder).filter(models.PracticeOrder.status == "OPEN",
                                                   models.PracticeOrder.product == "INTRADAY",
                                                   models.PracticeOrder.session_date <= now.date().isoformat()):
        o.status, o.reason, o.reserved_cash = "CANCELLED", "Intraday auto square-off", 0.0
    db.flush()
    for pos in db.query(models.PracticePosition).filter(models.PracticePosition.product == "INTRADAY",
                                                         models.PracticePosition.quantity > 0).all():
        user = db.get(models.User, pos.user_id)
        try:
            exit_position(db, user, pos.symbol, "INTRADAY", source="square_off", now=now)
            closed += 1
        except AppError as exc:
            log.warning("square-off %s for user %s failed: %s", pos.symbol, pos.user_id, exc)
    db.commit()
    return {"squared_off": closed} if closed else {}


def end_of_day(db: Session, now: Optional[datetime] = None) -> Dict[str, Any]:
    """After the close: expire the day's open orders and record every account's value."""
    now = calendar.as_ist(now or calendar.now_ist())
    today = now.date().isoformat()
    expired = 0
    for o in db.query(models.PracticeOrder).filter(models.PracticeOrder.status == "OPEN",
                                                   models.PracticeOrder.session_date <= today):
        o.status, o.reason, o.reserved_cash = "EXPIRED", "Day order expired at the close", 0.0
        expired += 1
    db.flush()
    snaps = 0
    for acct in db.query(models.PracticeAccount).all():
        user = db.get(models.User, acct.user_id)
        s = summary(db, user)
        row = db.query(models.PracticeSnapshot).filter_by(user_id=acct.user_id, date=today).first()
        if row is None:
            db.add(models.PracticeSnapshot(user_id=acct.user_id, date=today, equity=s["equity"], cash=s["cash"]))
        else:
            row.equity, row.cash = s["equity"], s["cash"]
        snaps += 1
    db.commit()
    return {"expired": expired, "snapshots": snaps}


def reset(db: Session, user: models.User) -> Dict[str, Any]:
    acct = account(db, user)
    for model in (models.PracticeOrder, models.PracticePosition, models.PracticeSnapshot):
        db.query(model).filter(model.user_id == user.id).delete()
    acct.cash, acct.starting_cash = STARTING_CASH, STARTING_CASH
    acct.reset_count = (acct.reset_count or 0) + 1
    acct.reset_at = utcnow()
    db.commit()
    return summary(db, user)


# ---------------------------------------------------------------- read models

def order_dict(o: models.PracticeOrder) -> Dict[str, Any]:
    return {"id": o.id, "symbol": o.symbol, "side": o.side, "product": o.product, "order_type": o.order_type,
            "quantity": o.quantity, "price": o.limit_price, "trigger_price": o.trigger_price,
            "stop_loss": o.stop_loss, "target": o.target, "parent_id": o.parent_id, "oco_group": o.oco_group,
            "status": o.status, "session_date": o.session_date, "is_amo": o.is_amo, "fill_price": o.fill_price,
            "filled_at": to_iso_utc(o.filled_at), "charges": o.charges, "realized_pnl": o.realized_pnl,
            "reason": o.reason, "source": o.source, "idea_id": o.idea_id, "created_at": to_iso_utc(o.created_at)}


def summary(db: Session, user: models.User, with_prices: bool = True) -> Dict[str, Any]:
    acct = account(db, user)
    positions = (db.query(models.PracticePosition).filter(models.PracticePosition.user_id == user.id)
                 .order_by(models.PracticePosition.updated_at.desc()).all())
    holding = [p for p in positions if p.quantity > 0]
    prices = {}
    if with_prices and holding:
        for p in holding:
            try:
                prices[p.symbol] = ltp(p.symbol)
            except AppError:
                prices[p.symbol] = p.avg_price
    rows, market_value, invested, unrealized = [], 0.0, 0.0, 0.0
    for p in positions:
        last = prices.get(p.symbol, p.avg_price)
        mv = last * p.quantity
        cost = p.avg_price * p.quantity
        un = mv - cost if p.quantity else 0.0
        market_value += mv
        invested += cost
        unrealized += un
        rows.append({"symbol": p.symbol, "product": p.product, "quantity": p.quantity, "avg_price": round(p.avg_price, 2),
                     "ltp": round(last, 2), "value": round(mv, 2), "unrealized_pnl": round(un, 2),
                     "unrealized_pct": round(un / cost * 100, 2) if cost else None,
                     "realized_pnl": p.realized_pnl, "charges": p.charges, "open": p.quantity > 0})
    filled = db.query(models.PracticeOrder).filter(models.PracticeOrder.user_id == user.id,
                                                   models.PracticeOrder.status == "FILLED").all()
    realized = sum(o.realized_pnl or 0 for o in filled)
    total_charges = sum(o.charges or 0 for o in filled)
    equity = acct.cash + market_value
    last_snap = (db.query(models.PracticeSnapshot).filter(models.PracticeSnapshot.user_id == user.id,
                                                          models.PracticeSnapshot.date < calendar.now_ist().date().isoformat())
                 .order_by(models.PracticeSnapshot.date.desc()).first())
    base = last_snap.equity if last_snap else acct.starting_cash
    sells = [o for o in filled if o.side == "SELL" and o.realized_pnl is not None]
    wins = [o for o in sells if o.realized_pnl > 0]
    return {
        "starting_cash": acct.starting_cash, "cash": round(acct.cash, 2), "available_cash": available_cash(db, acct),
        "invested": round(invested, 2), "market_value": round(market_value, 2), "equity": round(equity, 2),
        "unrealized_pnl": round(unrealized, 2), "realized_pnl": round(realized, 2), "charges": round(total_charges, 2),
        "net_pnl": round(equity - acct.starting_cash, 2),
        "net_pnl_pct": round((equity / acct.starting_cash - 1) * 100, 2),
        "today_pnl": round(equity - base, 2), "today_pnl_pct": round((equity / base - 1) * 100, 2) if base else None,
        "closed_trades": len(sells), "win_rate": round(len(wins) / len(sells) * 100, 1) if sells else None,
        "positions": rows, "open_orders": len(_open_orders(db, user.id)), "reset_count": acct.reset_count,
        "market": calendar.market_status(),
    }


def history(db: Session, user: models.User) -> Dict[str, Any]:
    acct = account(db, user)
    snaps = (db.query(models.PracticeSnapshot).filter(models.PracticeSnapshot.user_id == user.id)
             .order_by(models.PracticeSnapshot.date).all())
    points = [{"date": s.date, "equity": s.equity} for s in snaps]
    by_day: Dict[str, Dict[str, float]] = {}
    filled = (db.query(models.PracticeOrder).filter(models.PracticeOrder.user_id == user.id,
                                                    models.PracticeOrder.status == "FILLED")
              .order_by(models.PracticeOrder.filled_at.desc()).all())
    for o in filled:
        day = _utc_to_ist(o.filled_at).date().isoformat() if o.filled_at else o.session_date
        d = by_day.setdefault(day, {"date": day, "realized_pnl": 0.0, "charges": 0.0, "orders": 0})
        d["realized_pnl"] = round(d["realized_pnl"] + (o.realized_pnl or 0), 2)
        d["charges"] = round(d["charges"] + (o.charges or 0), 2)
        d["orders"] += 1
    return {"starting_cash": acct.starting_cash, "equity_curve": points,
            "daily": sorted(by_day.values(), key=lambda x: x["date"], reverse=True),
            "trades": [order_dict(o) for o in filled[:200]]}


def orders(db: Session, user: models.User, status: Optional[str] = None, limit: int = 200) -> List[Dict[str, Any]]:
    q = db.query(models.PracticeOrder).filter(models.PracticeOrder.user_id == user.id)
    if status == "open":
        q = q.filter(models.PracticeOrder.status == "OPEN")
    return [order_dict(o) for o in q.order_by(models.PracticeOrder.created_at.desc()).limit(limit)]


IDEA_MAX_POSITION_PCT = 25.0  # one idea may use at most a quarter of the account, so several can run at once


def order_from_idea(db: Session, user: models.User, idea: models.TradeIdea,
                    risk_pct: float = 1.0) -> List[models.PracticeOrder]:
    """Place an agent idea the way the agent trades it, sized so a stop-out loses about `risk_pct`% of the account.

    Half the shares exit at target 1 and the rest at target 2; when target 1 fills, the stop on the rest moves
    up to the entry price (see `_fill`). Without the position cap a tight stop sizes the first idea at nearly the
    whole account (11 Dec 2026: MAXHEALTH took 89 shares, ₹97k) and every later idea that day gets one or two
    shares or none at all."""
    if idea.shadow or idea.status not in ("WATCHING", "ACTIVE"):
        raise AppError("This idea is no longer open", 409, "idea_closed")
    s = summary(db, user, with_prices=False)
    risk = idea.entry - idea.stop
    if risk <= 0:
        raise AppError("The idea has no valid stop", 422, "invalid_idea")
    qty = int(min(s["equity"] * risk_pct / 100 / risk,
                  s["equity"] * IDEA_MAX_POSITION_PCT / 100 / idea.entry,
                  s["available_cash"] * 0.98 / idea.entry))
    if qty < 1:
        raise AppError("Not enough cash for even one share of this idea", 422, "insufficient_funds")
    kind = {"NOW": "MARKET", "PULLBACK": "LIMIT", "BREAKOUT": "SL"}.get(idea.entry_type, "MARKET")
    if kind == "SL" and ltp(idea.symbol) >= idea.entry:  # already above the breakout level: buy now
        kind = "MARKET"
    split = [(qty // 2, idea.target1), (qty - qty // 2, idea.target2)]         if idea.target2 and idea.target2 > idea.target1 and qty >= 2 else [(qty, idea.target1)]
    return [place_order(db, user, symbol=idea.symbol, side="BUY", product="INTRADAY", order_type=kind, quantity=q,
                        price=idea.entry if kind == "LIMIT" else None,
                        trigger_price=idea.entry if kind == "SL" else None,
                        stop_loss=idea.stop, target=target, source="agent", idea_id=idea.id)
            for q, target in split]

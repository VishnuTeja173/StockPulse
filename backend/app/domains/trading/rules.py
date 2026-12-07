"""Pure trading rules, adapted for NSE from the day-trader skill (long only, paper only).

Nothing here touches the network or the database, so every rule is unit-tested directly.
Money is INR; times are IST.
"""
import hashlib
import math
from dataclasses import asdict, dataclass, field
from datetime import date, datetime, time
from typing import Dict, List, Optional, Sequence

from app.market import calendar

TICK = 0.05                 # NSE equity tick size used for rounding plan prices
MIN_RISK_PCT = 0.05         # a stop closer than 0.05% of price sits inside the spread's noise
ATR_BARS = 14
FRESH_QUOTE_SECONDS = 15 * 60
STOP_RULES = ("or_mid", "or_low", "pct", "atr", "price")
LEGACY_STOP_RULES = {"percent": "pct"}


class PlanError(ValueError):
    """A plan the rules refuse; the message says why, in plain words."""


# ---------------------------------------------------------------- rounding

def _ticks(value: float) -> float:
    return round(value / TICK, 6)


def floor_tick(value: float) -> float:
    """A long's stop: round down to the tick, away from the entry."""
    return round(math.floor(_ticks(value)) * TICK, 2)


def round_tick(value: float) -> float:
    """Entries and targets: nearest tick, halves up."""
    return round(math.floor(_ticks(value) + 0.5) * TICK, 2)


# ---------------------------------------------------------------- session window

@dataclass
class Window:
    no_entries_before: time
    no_entries_after: time
    flat_by: time


def window_from(no_entries_before: str = "09:30", no_entries_after: str = "15:00", flat_by: str = "15:15") -> Window:
    return Window(calendar.parse_hhmm(no_entries_before), calendar.parse_hhmm(no_entries_after),
                  calendar.parse_hhmm(flat_by))


def session_window(day: date, window: Window) -> Optional[Window]:
    """The entry window for a day, clipped to the session; None when the market is closed.

    Special sessions (e.g. Muhurat trading) are short: entries open after the first 15
    minutes and stop 15 minutes before the end, flat 5 minutes before the end.
    """
    bounds = calendar.session_bounds(day)
    if not bounds:
        return None
    if bounds.special:
        open_min = bounds.open.hour * 60 + bounds.open.minute
        close_min = bounds.close.hour * 60 + bounds.close.minute
        to_t = lambda m: time(m // 60, m % 60)  # noqa: E731
        return Window(to_t(open_min + 15), to_t(close_min - 15), to_t(close_min - 5))
    return Window(max(window.no_entries_before, bounds.open), min(window.no_entries_after, bounds.close),
                  min(window.flat_by, bounds.close))


def entry_window_state(at: datetime, window: Window) -> Dict[str, object]:
    """Is a new entry allowed at `at`? Returns {allowed, reason}."""
    at = calendar.as_ist(at)
    day_window = session_window(at.date(), window)
    if day_window is None:
        name = calendar.holiday_name(at.date())
        return {"allowed": False, "reason": f"NSE is closed today ({name})." if name else "NSE is closed today."}
    t = at.time()
    if t < day_window.no_entries_before:
        return {"allowed": False,
                "reason": f"No new entries before {day_window.no_entries_before.strftime('%H:%M')} IST."}
    if t > day_window.no_entries_after:
        return {"allowed": False,
                "reason": f"No new entries after {day_window.no_entries_after.strftime('%H:%M')} IST."}
    if t >= day_window.flat_by:
        return {"allowed": False, "reason": "Past the flat-by time; intraday positions are being squared off."}
    return {"allowed": True, "reason": ""}


# ---------------------------------------------------------------- plan (stop + target)

def atr_of_bars(highs: Sequence[float], lows: Sequence[float], closes: Sequence[float], n: int = ATR_BARS):
    """Mean true range of the last n session bars (the skill's definition). The first bar of
    the session uses its own high - low. Returns (atr, bars_used)."""
    trs, prev = [], None
    for h, lo, c in zip(highs, lows, closes):
        tr = h - lo
        if prev is not None:
            tr = max(tr, abs(h - prev), abs(lo - prev))
        trs.append(tr)
        prev = c
    use = trs[-n:]
    if not use:
        raise PlanError("an ATR stop needs the session's bars up to the entry")
    return sum(use) / len(use), len(use)


def compute_plan(entry: float, stop_rule: str = "or_mid", *, or_high: Optional[float] = None,
                 or_low: Optional[float] = None, stop_pct: float = 1.0, stop_price: Optional[float] = None,
                 atr: Optional[float] = None, atr_k: float = 1.0, target_r: float = 2.0,
                 target_price: Optional[float] = None) -> Dict[str, object]:
    """Stop, target and risk per share for a long entry, or PlanError with the reason."""
    stop_rule = LEGACY_STOP_RULES.get(stop_rule, stop_rule)
    if stop_rule not in STOP_RULES:
        raise PlanError(f"Unknown stop rule '{stop_rule}'. Use one of: {', '.join(STOP_RULES)}.")
    e = round_tick(float(entry))
    if e <= 0:
        raise PlanError("The entry price must be above ₹0.")
    if stop_rule in ("or_mid", "or_low"):
        if or_high is None or or_low is None:
            raise PlanError("An opening-range stop needs the opening range.")
        if or_high <= or_low:
            raise PlanError("The opening-range high must be above its low.")
        raw = (or_high + or_low) / 2 if stop_rule == "or_mid" else or_low
        label = "opening-range midpoint" if stop_rule == "or_mid" else "opening-range low"
    elif stop_rule == "pct":
        if not 0.1 <= stop_pct <= 20:
            raise PlanError("A percent stop must be between 0.1% and 20%.")
        raw, label = e * (1 - stop_pct / 100), f"{stop_pct:g}% under the entry"
    elif stop_rule == "atr":
        if atr is None or atr <= 0:
            raise PlanError("An ATR stop needs the session's bars up to the entry.")
        if not 0.25 <= atr_k <= 10:
            raise PlanError("The ATR multiple must be between 0.25 and 10.")
        raw, label = e - atr_k * atr, f"{atr_k:g} × ATR({ATR_BARS}) under the entry"
    else:
        if stop_price is None:
            raise PlanError("A price stop needs a stop price.")
        raw, label = float(stop_price), "your price"
    stop = floor_tick(raw)
    if stop >= e:
        raise PlanError(f"The stop ₹{stop:.2f} ({label}) is at or above the entry ₹{e:.2f}: "
                        "a long's stop goes under the entry.")
    if stop <= 0:
        raise PlanError("The stop works out to ₹0 or less; pick a higher stop.")
    risk = round(e - stop, 2)
    min_risk = e * MIN_RISK_PCT / 100
    if risk < min_risk - 1e-9:
        raise PlanError(f"The stop is only ₹{risk:.2f} under the entry, less than {MIN_RISK_PCT}% of the price "
                        f"(₹{min_risk:.2f}): too tight to survive the spread. Widen it.")
    if target_price is not None:
        target = round_tick(float(target_price))
    else:
        if not 0.5 <= target_r <= 10:
            raise PlanError("The target must be between 0.5R and 10R.")
        target = round_tick(e + target_r * risk)
    if target <= e:
        raise PlanError(f"The target ₹{target:.2f} is at or below the entry ₹{e:.2f}.")
    return {"entry": e, "stop": stop, "target": target, "risk_per_share": risk,
            "reward_risk": round((target - e) / risk, 2), "stop_rule": stop_rule, "stop_label": label}


# ---------------------------------------------------------------- settings snapshot

@dataclass
class RiskSettings:
    account_equity_inr: float = 100000.0
    max_loss_per_trade_inr: float = 1000.0
    max_daily_loss_inr: float = 3000.0
    max_trades_per_day: int = 3
    max_orders_per_day: int = 10
    max_position_pct: float = 75.0
    cash_buffer_pct: float = 10.0
    min_order_inr: float = 500.0
    max_order_inr: float = 75000.0
    min_reward_risk: float = 1.0
    no_entries_before: str = "09:30"
    no_entries_after: str = "15:00"
    flat_by: str = "15:15"
    blocked_symbols: List[str] = field(default_factory=list)
    regime_gate: bool = False
    min_volume_x: float = 0.0

    @classmethod
    def from_row(cls, row) -> "RiskSettings":
        values = {k: getattr(row, k) for k in cls.__dataclass_fields__ if getattr(row, k, None) is not None}
        values["blocked_symbols"] = [s.upper() for s in (values.get("blocked_symbols") or [])]
        return cls(**values)

    def to_dict(self) -> dict:
        return asdict(self)

    def window(self) -> Window:
        return window_from(self.no_entries_before, self.no_entries_after, self.flat_by)


# ---------------------------------------------------------------- sizing

def size_position(entry: float, stop: float, target: float, settings: RiskSettings, open_notional: float = 0.0,
                  fresh_price: Optional[float] = None, symbol: str = "") -> Dict[str, object]:
    """Shares = floor(min of 4 limits), sized at the higher of the plan entry and a fresh quote."""
    reasons: List[str] = []
    size_at = max(entry, fresh_price) if fresh_price else entry
    risk = size_at - stop
    if risk <= 0:
        return {"shares": 0, "size_at": size_at, "limits": {}, "binding": None,
                "refused": True, "reasons": ["The fresh price is already at or below the stop."]}
    equity = settings.account_equity_inr
    buffer = equity * settings.cash_buffer_pct / 100
    limits = {
        "max_loss": settings.max_loss_per_trade_inr / (entry - stop),
        "position_cap": equity * settings.max_position_pct / 100 / size_at,
        "max_order": settings.max_order_inr / size_at,
        "cash": max(0.0, equity - buffer - open_notional) / size_at,
    }
    binding = min(limits, key=limits.get)
    shares = int(math.floor(limits[binding] + 1e-9))
    notional = round(shares * size_at, 2)
    rr = (target - entry) / (entry - stop)
    if symbol and symbol.upper() in settings.blocked_symbols:
        reasons.append(f"{symbol.upper()} is on your blocked list.")
    if shares <= 0:
        reasons.append(f"The {binding.replace('_', ' ')} limit allows 0 shares at ₹{size_at:.2f}.")
    elif notional < settings.min_order_inr:
        reasons.append(f"The order (₹{notional:,.0f}) is under your minimum order ₹{settings.min_order_inr:,.0f}.")
    if rr < settings.min_reward_risk - 1e-9:
        reasons.append(f"Reward:risk {rr:.2f} is under your minimum {settings.min_reward_risk:g}.")
    return {"shares": shares if not reasons else 0, "suggested_shares": shares, "size_at": round(size_at, 2),
            "notional": notional, "max_loss": round(shares * (entry - stop), 2), "reward_risk": round(rr, 2),
            "limits": {k: int(math.floor(v + 1e-9)) for k, v in limits.items()}, "binding": binding,
            "refused": bool(reasons), "reasons": reasons}


# ---------------------------------------------------------------- risk gate

@dataclass
class Order:
    symbol: str
    quantity: int
    entry: float
    stop: float
    target: float
    trade_id: Optional[int] = None


@dataclass
class BookState:
    """What the gate needs to know about today's paper activity."""
    open_notional: float = 0.0
    open_symbols: List[str] = field(default_factory=list)
    pending_symbols: List[str] = field(default_factory=list)
    entries_today: int = 0
    orders_today: int = 0
    entry_max_losses_today: float = 0.0
    symbol_open_notional: Dict[str, float] = field(default_factory=dict)


def fingerprint(order: Order, day: date) -> str:
    raw = f"{order.symbol.upper()}|{order.quantity}|{order.entry:.2f}|{order.stop:.2f}|{order.target:.2f}|{day}"
    return hashlib.sha256(raw.encode()).hexdigest()[:16]


def risk_check(order: Order, settings: RiskSettings, book: BookState, at: datetime,
               regime: Optional[str] = None, count_new_order: bool = True) -> Dict[str, object]:
    """PASS/BLOCK with every reason (not just the first), mirroring trader-risk for entries."""
    at = calendar.as_ist(at)
    blocks: List[Dict[str, str]] = []
    warnings: List[str] = []

    def block(check: str, message: str):
        blocks.append({"check": check, "message": message})

    symbol = order.symbol.upper()
    if order.quantity <= 0 or order.entry <= 0 or order.stop <= 0 or order.target <= 0:
        block("format", "Quantity and prices must all be positive.")
    if not order.stop < order.entry < order.target:
        block("long_only", "Long only: the stop must be under the entry and the target above it.")
    if symbol in settings.blocked_symbols:
        block("blocked", f"{symbol} is on your blocked list.")
    notional = order.quantity * order.entry
    if notional < settings.min_order_inr:
        block("size", f"Order ₹{notional:,.0f} is under the minimum ₹{settings.min_order_inr:,.0f}.")
    if notional > settings.max_order_inr:
        block("size", f"Order ₹{notional:,.0f} is over the maximum ₹{settings.max_order_inr:,.0f}.")
    position = notional + book.symbol_open_notional.get(symbol, 0.0)
    cap = settings.account_equity_inr * settings.max_position_pct / 100
    if position > cap:
        block("position", f"{symbol} would be ₹{position:,.0f}, over {settings.max_position_pct:g}% of the "
                          f"account (₹{cap:,.0f}).")
    usable = settings.account_equity_inr * (1 - settings.cash_buffer_pct / 100)
    if book.open_notional + notional > usable:
        block("cash_buffer", f"Open positions plus this order (₹{book.open_notional + notional:,.0f}) would dip "
                             f"into the {settings.cash_buffer_pct:g}% cash buffer.")
    risk_per_share = order.entry - order.stop
    max_loss = round(order.quantity * risk_per_share, 2)
    if risk_per_share > 0 and max_loss > settings.max_loss_per_trade_inr:
        block("loss", f"Max loss at the stop ₹{max_loss:,.2f} is over the per-trade limit "
                      f"₹{settings.max_loss_per_trade_inr:,.2f}.")
    if risk_per_share > 0:
        rr = (order.target - order.entry) / risk_per_share
        if rr < settings.min_reward_risk - 1e-9:
            block("reward_risk", f"Reward:risk {rr:.2f} is under the minimum {settings.min_reward_risk:g}.")
    daily = book.entry_max_losses_today + max_loss
    if daily > settings.max_daily_loss_inr:
        block("daily_loss", f"Today's entries could lose ₹{daily:,.2f} at their stops, over the daily limit "
                            f"₹{settings.max_daily_loss_inr:,.2f}.")
    if book.entries_today >= settings.max_trades_per_day:
        block("trades", f"{book.entries_today} entries already today (limit {settings.max_trades_per_day}).")
    if count_new_order and book.orders_today >= settings.max_orders_per_day:
        block("orders", f"{book.orders_today} orders already today (limit {settings.max_orders_per_day}).")
    window = entry_window_state(at, settings.window())
    if not window["allowed"]:
        block("window", str(window["reason"]))
    if symbol in book.open_symbols:
        block("duplicate", f"You already hold an open paper position in {symbol}.")
    elif symbol in book.pending_symbols:
        block("duplicate", f"You already have a pending paper order in {symbol}.")
    if settings.regime_gate and regime == "STRESSED":
        block("regime", "The market regime is STRESSED and your regime gate blocks new entries.")
    elif regime in ("WEAK", "STRESSED"):
        warnings.append(f"The market regime is {regime}; breakouts fail more often in weak markets.")
    return {"verdict": "BLOCK" if blocks else "PASS", "blocks": blocks, "warnings": warnings,
            "fingerprint": fingerprint(order, at.date()), "max_loss": max_loss, "notional": round(notional, 2),
            "daily_max_loss_after": round(daily, 2), "checked_at": at.isoformat(timespec="seconds")}


# ---------------------------------------------------------------- time machine verdict

COIN_FLIP = 0.05
STRONG = 0.15
MANY_NEITHER = 0.40


def break_even_win_rate(r: float) -> float:
    return 1.0 / (1.0 + r)


def verdict(p_target: float, p_stop: float, p_neither: float, r: float, avg_r: Optional[float] = None) -> dict:
    """Compare the target's share of decided replays with the break-even rate 1/(1+R)."""
    notes: List[str] = []
    decided = p_target + p_stop
    even = break_even_win_rate(r)
    if decided <= 0:
        return {"label": "UNDECIDED", "headline": "No replay reached the target or the stop before flat-by.",
                "edge": None, "share": None, "break_even": round(even, 4), "notes": notes}
    share = p_target / decided
    edge = share - even
    one_r = abs(r - 1.0) < 0.005
    if abs(edge) < COIN_FLIP:
        label, head = "COIN_FLIP", ("Close to a coin flip" if one_r else "Close to break-even")
    elif abs(edge) < STRONG:
        label = "LEANS_TARGET" if edge > 0 else "LEANS_STOP"
        head = "Leans toward the target" if edge > 0 else "Leans toward the stop"
    else:
        label = "STRONG_TARGET" if edge > 0 else "STRONG_STOP"
        head = "Strongly toward the target" if edge > 0 else "Strongly toward the stop"
    odds = f"target first {p_target * 100:.1f}% vs stop first {p_stop * 100:.1f}%"
    headline = (f"{head}: {odds}." if one_r else
                f"{head}: at {r:g}R the target must come first in {even * 100:.0f}% of decided replays; "
                f"it did in {share * 100:.0f}% ({odds}).")
    if p_neither > MANY_NEITHER:
        notes.append(f"{p_neither * 100:.1f}% of replays hit neither before flat-by; the closing price decides those.")
    if avg_r is not None and abs(edge) >= COIN_FLIP and avg_r != 0 and (avg_r > 0) != (edge > 0):
        notes.append(f"Average R is {avg_r:+.3f} all the same: replays that hit neither pull it the other way.")
    return {"label": label, "headline": headline, "edge": round(edge, 4), "share": round(share, 4),
            "break_even": round(even, 4), "notes": notes}

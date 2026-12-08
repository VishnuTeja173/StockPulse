"""NSE trading calendar: holidays, special sessions and IST session helpers."""
import json
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from functools import lru_cache
from typing import Dict, Optional

from app.core.config import DATA_DIR
from app.core.timeutil import IST

CALENDAR_FILE = DATA_DIR / "nse_calendar.json"
DEFAULT_OPEN = time(9, 15)
DEFAULT_CLOSE = time(15, 30)


def parse_hhmm(value: str) -> time:
    hours, minutes = value.strip().split(":")
    return time(int(hours), int(minutes))


# Written by app.market.calendar_sync from NSE's holiday API; overrides the bundled holidays per year.
SYNC_FILE = DATA_DIR / "nse_calendar_synced.json"


def _read_json(path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, ValueError):
        return {}


@lru_cache
def _calendar() -> dict:
    bundled = _read_json(CALENDAR_FILE) or {"years": {}}
    years = {y: dict(v) for y, v in bundled.get("years", {}).items()}
    synced = _read_json(SYNC_FILE)
    for year, entry in synced.get("years", {}).items():
        merged = dict(years.get(year, {}))
        merged["holidays"] = dict(entry.get("holidays", {}))
        merged["source"] = synced.get("source", "NSE holiday-master API")
        merged["synced_at"] = synced.get("synced_at")
        merged["status"] = "official"
        years[year] = merged
    return {**bundled, "years": years}


def reload() -> None:
    _calendar.cache_clear()


def _year(day: date) -> dict:
    return _calendar().get("years", {}).get(str(day.year), {})


def year_status(day: date) -> str:
    """'official' (NSE circular or API), 'tentative' (published estimates) or 'missing' (weekends only)."""
    entry = _year(day)
    if not entry:
        return "missing"
    return entry.get("status", "official")


def is_year_verified(day: date) -> bool:
    return year_status(day) == "official"


def holiday_name(day: date) -> Optional[str]:
    return _year(day).get("holidays", {}).get(day.isoformat())


def special_session(day: date) -> Optional[dict]:
    return _year(day).get("special_sessions", {}).get(day.isoformat())


def is_trading_day(day: date) -> bool:
    if special_session(day):
        return True
    if day.weekday() >= 5:
        return False
    return holiday_name(day) is None


@dataclass
class SessionBounds:
    day: date
    open: time
    close: time
    special: Optional[str] = None

    def open_dt(self) -> datetime:
        return datetime.combine(self.day, self.open, tzinfo=IST)

    def close_dt(self) -> datetime:
        return datetime.combine(self.day, self.close, tzinfo=IST)


def session_bounds(day: date) -> Optional[SessionBounds]:
    special = special_session(day)
    if special:
        return SessionBounds(day, parse_hhmm(special["open"]), parse_hhmm(special["close"]), special.get("name"))
    if not is_trading_day(day):
        return None
    return SessionBounds(day, DEFAULT_OPEN, DEFAULT_CLOSE)


def now_ist() -> datetime:
    return datetime.now(IST)


def as_ist(value: datetime) -> datetime:
    return value.astimezone(IST) if value.tzinfo else value.replace(tzinfo=IST)


def is_market_open(at: Optional[datetime] = None) -> bool:
    at = as_ist(at or now_ist())
    bounds = session_bounds(at.date())
    return bool(bounds and bounds.open <= at.time() < bounds.close)


def minutes_to_close(at: Optional[datetime] = None) -> Optional[int]:
    at = as_ist(at or now_ist())
    bounds = session_bounds(at.date())
    if not bounds or at.time() >= bounds.close:
        return None
    return int((bounds.close_dt() - at).total_seconds() // 60)


def next_trading_day(after: date) -> date:
    day = after + timedelta(days=1)
    for _ in range(30):
        if is_trading_day(day) and not special_session(day):
            return day
        day += timedelta(days=1)
    return day


def market_status(at: Optional[datetime] = None) -> Dict[str, object]:
    """A UI-ready description of the market state in IST."""
    at = as_ist(at or now_ist())
    day = at.date()
    bounds = session_bounds(day)
    holiday = holiday_name(day)
    if bounds and bounds.open <= at.time() < bounds.close:
        state = "OPEN"
    elif bounds and at.time() < bounds.open:
        state = "PRE_OPEN"
    elif holiday:
        state = "HOLIDAY"
    elif day.weekday() >= 5 and not bounds:
        state = "WEEKEND"
    else:
        state = "CLOSED"
    return {
        "state": state,
        "now_ist": at.isoformat(timespec="seconds"),
        "trading_day": bool(bounds),
        "holiday": holiday,
        "special_session": bounds.special if bounds else None,
        "session_open": bounds.open.strftime("%H:%M") if bounds else None,
        "session_close": bounds.close.strftime("%H:%M") if bounds else None,
        "next_trading_day": next_trading_day(day).isoformat(),
        "calendar_verified": is_year_verified(day),
        "calendar_status": year_status(day),
    }

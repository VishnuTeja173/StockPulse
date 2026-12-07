"""Time helpers. The database stores naive UTC; the market runs on IST."""
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")
UTC = timezone.utc


def utcnow() -> datetime:
    """Naive UTC 'now', matching how DateTime columns are stored."""
    return datetime.now(UTC).replace(tzinfo=None)


def now_ist() -> datetime:
    return datetime.now(IST)


def to_iso_utc(value):
    return value.isoformat() + "Z" if value else None

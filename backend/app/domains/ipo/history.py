"""Historical NSE IPO outcomes: the evidence behind the IPO outlook's confidence numbers.

For every past NSE issue (mainboard and SME) we keep the final subscription by category from
NSE's issue page and the listing-day result from the first trading day's prices:

    listing_gain_pct  = first-day open  / issue price - 1   (NSE's price discovery sets the open)
    day1_close_pct    = first-day close / issue price - 1
    day5_close_pct    = fifth-day close / issue price - 1   (short-term holding)

The table lives in data/ipo_history/nse_ipo_outcomes.csv (committed, refreshed weekly). Build or
extend it with `python scripts/build_ipo_history.py`.
"""
import logging
import math
import os
import re
import tempfile
import time
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

import pandas as pd
import requests

log = logging.getLogger("stockpulse.ipo.history")

DATA_DIR = Path(__file__).resolve().parents[3] / "data" / "ipo_history"
HISTORY_FILE = DATA_DIR / "nse_ipo_outcomes.csv"
NSE_HOME = "https://www.nseindia.com/market-data/all-upcoming-issues-ipo"
PAST_ISSUES = "https://www.nseindia.com/api/public-past-issues"
ISSUE_DETAIL = "https://www.nseindia.com/api/ipo-detail"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
                  "Chrome/124.0 Safari/537.36",
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "en-US,en;q=0.9",
    "Referer": NSE_HOME,
}
COLUMNS = ["symbol", "company", "segment", "issue_type", "open_date", "close_date", "listing_date",
           "issue_price", "offered_cr", "sub_qib", "sub_nii", "sub_retail", "sub_total",
           "listing_gain_pct", "day1_close_pct", "day5_close_pct", "nifty_20d_pct", "fetched_at"]


def _num(value: Any) -> Optional[float]:
    if value in (None, "", "-"):
        return None
    try:
        out = float(str(value).replace(",", "").replace("Rs.", "").strip())
    except ValueError:
        return None
    return out if math.isfinite(out) else None


def _date(value: Any) -> Optional[date]:
    text = str(value or "").strip()
    for fmt in ("%d-%b-%Y", "%d-%B-%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(text.title() if "%b" in fmt or "%B" in fmt else text, fmt).date()
        except ValueError:
            continue
    return None


def nse_session(timeout: float = 15) -> requests.Session:
    session = requests.Session()
    session.headers.update(HEADERS)
    session.get(NSE_HOME, timeout=timeout)  # cookies
    return session


def past_issues(session: requests.Session, start: date, end: date, timeout: float = 30) -> List[Dict[str, Any]]:
    """NSE's list of past issues (all segments) with a listing date between start and end."""
    response = session.get(PAST_ISSUES, params={"from_date": start.strftime("%d-%m-%Y"),
                                                "to_date": end.strftime("%d-%m-%Y")}, timeout=timeout)
    response.raise_for_status()
    rows = response.json()
    out = []
    for row in rows if isinstance(rows, list) else []:
        listing = _date(row.get("listingDate"))
        price = _num(row.get("issuePrice"))
        symbol = (row.get("symbol") or "").strip().upper()
        if not symbol or not listing or not price or not (start <= listing <= end):
            continue
        kind = (row.get("securityType") or "").upper()
        if kind not in ("SME", "EQUITY", "EQ"):
            continue  # debt, InvITs, REITs
        out.append({"symbol": symbol, "company": (row.get("companyName") or row.get("company") or "").strip(),
                    "segment": "SME" if kind == "SME" else "Mainboard",
                    "issue_type": (row.get("issueType") or "").strip(),
                    "open_date": _date(row.get("ipoStartDate")), "close_date": _date(row.get("ipoEndDate")),
                    "listing_date": listing, "issue_price": price})
    return out


def _category(name: str) -> Optional[str]:
    name = (name or "").lower()
    if name.startswith("total"):
        return "total"
    if "qualified institutional" in name:
        return "qib"
    if name.startswith("non institutional"):
        return "nii"
    if "retail" in name:
        return "retail"
    return None


def parse_subscription(detail: Dict[str, Any], issue_price: Optional[float]) -> Dict[str, Optional[float]]:
    """Final subscription (times) by category, and the bid-portion size in crore, from ipo-detail."""
    out: Dict[str, Optional[float]] = {"sub_qib": None, "sub_nii": None, "sub_retail": None, "sub_total": None,
                                       "offered_cr": None}
    rows = ((detail.get("activeCat") or {}).get("dataList") or [])
    for row in rows:
        key = _category(row.get("category"))
        times = _num(row.get("noOfTotalMeant"))
        if key and times and times > 0 and out[f"sub_{key}"] is None:
            out[f"sub_{key}"] = round(times, 2)
        if key == "total":
            offered = _num(row.get("noOfShareOffered"))
            if offered and issue_price:
                out["offered_cr"] = round(offered * issue_price / 1e7, 2)
    if out["sub_total"] is None:  # older pages only carry bidDetails
        for row in detail.get("bidDetails") or []:
            key = _category(row.get("category"))
            times = _num(row.get("noOfTime"))
            if key and times and times > 0 and out[f"sub_{key}"] is None:
                out[f"sub_{key}"] = round(times, 2)
    return out


def issue_detail(session: requests.Session, symbol: str, segment: str, timeout: float = 20) -> Dict[str, Any]:
    series = "SME" if segment == "SME" else "EQ"
    response = session.get(ISSUE_DETAIL, params={"symbol": symbol, "series": series}, timeout=timeout)
    response.raise_for_status()
    return response.json()


def listing_outcome(symbol: str, listing: date, issue_price: float) -> Dict[str, Optional[float]]:
    """Listing-day open/close and day-5 close against the issue price (yfinance daily bars)."""
    import yfinance as yf

    out = {"listing_gain_pct": None, "day1_close_pct": None, "day5_close_pct": None}
    bars = yf.Ticker(f"{symbol}.NS").history(start=listing.isoformat(),
                                              end=(listing + timedelta(days=14)).isoformat(),
                                              interval="1d", auto_adjust=False)
    if bars is None or bars.empty:
        return out
    bars = bars[[d.date() >= listing for d in bars.index]]
    if bars.empty or bars.index[0].date() > listing + timedelta(days=3):
        return out  # the first bar is not the listing day: data gap or a later symbol change

    def pct(value: float) -> float:
        return round((float(value) / issue_price - 1) * 100, 2)

    out["listing_gain_pct"] = pct(bars["Open"].iloc[0])
    out["day1_close_pct"] = pct(bars["Close"].iloc[0])
    if len(bars) >= 5:
        out["day5_close_pct"] = pct(bars["Close"].iloc[4])
    return out


def _nifty_20d(listing_dates: Iterable[date]) -> Dict[date, Optional[float]]:
    """NIFTY 50's 20-session return up to the day before each listing (the market mood)."""
    import yfinance as yf

    dates = sorted(set(listing_dates))
    if not dates:
        return {}
    closes = yf.Ticker("^NSEI").history(start=(dates[0] - timedelta(days=45)).isoformat(),
                                        end=(dates[-1] + timedelta(days=1)).isoformat(), interval="1d")["Close"]
    closes.index = [d.date() for d in closes.index]
    out = {}
    for day in dates:
        before = closes[[d < day for d in closes.index]]
        out[day] = round((float(before.iloc[-1]) / float(before.iloc[-21]) - 1) * 100, 2) if len(before) > 21 else None
    return out


def load() -> pd.DataFrame:
    if not HISTORY_FILE.exists():
        return pd.DataFrame(columns=COLUMNS)
    frame = pd.read_csv(HISTORY_FILE)
    for col in ("open_date", "close_date", "listing_date"):
        frame[col] = pd.to_datetime(frame[col], errors="coerce").dt.date
    return frame


def _save(frame: pd.DataFrame) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    frame = frame.sort_values(["listing_date", "symbol"]).reset_index(drop=True)
    fd, tmp = tempfile.mkstemp(dir=DATA_DIR, suffix=".csv")
    os.close(fd)
    frame[COLUMNS].to_csv(tmp, index=False)
    os.replace(tmp, HISTORY_FILE)


def update(start: Optional[date] = None, end: Optional[date] = None, pause: float = 0.6,
           limit: Optional[int] = None, refresh_incomplete: bool = True) -> Dict[str, Any]:
    """Add every NSE issue listed between start and end (default: the last 3 years, up to 2 days
    ago) that is not in the file yet; rows still missing their day-5 result are retried."""
    today = date.today()
    end = end or today - timedelta(days=2)
    start = start or today - timedelta(days=3 * 365)
    existing = load()
    known = {} if existing.empty else {row.symbol: row for row in existing.itertuples(index=False)}
    session = nse_session()
    issues = []
    cursor = start
    while cursor <= end:  # NSE caps the window; walk it a quarter at a time
        chunk_end = min(end, cursor + timedelta(days=90))
        issues.extend(past_issues(session, cursor, chunk_end))
        cursor = chunk_end + timedelta(days=1)
        time.sleep(pause)
    todo = []
    for issue in issues:
        row = known.get(issue["symbol"])
        complete = row is not None and not (isinstance(row.day5_close_pct, float) and math.isnan(row.day5_close_pct))
        if row is None or (refresh_incomplete and not complete and issue["listing_date"] >= today - timedelta(days=30)):
            todo.append(issue)
    if limit:
        todo = todo[:limit]
    moods = _nifty_20d(i["listing_date"] for i in todo)
    added, failed = [], 0
    for n, issue in enumerate(todo, 1):
        record = {**issue, "fetched_at": datetime.utcnow().isoformat(timespec="seconds"),
                  "nifty_20d_pct": moods.get(issue["listing_date"])}
        try:
            record.update(parse_subscription(issue_detail(session, issue["symbol"], issue["segment"]),
                                             issue["issue_price"]))
        except Exception as exc:  # noqa: BLE001
            log.info("NSE detail failed for %s: %s", issue["symbol"], type(exc).__name__)
            if n % 40 == 0:
                session = nse_session()
        try:
            record.update(listing_outcome(issue["symbol"], issue["listing_date"], issue["issue_price"]))
        except Exception as exc:  # noqa: BLE001
            log.info("Listing prices failed for %s: %s", issue["symbol"], type(exc).__name__)
            failed += 1
        added.append(record)
        if n % 50 == 0:
            _merge_save(existing, added)  # checkpoint: a long first build survives an interruption
        time.sleep(pause)
    if added:
        _merge_save(existing, added)
    return {"issues_seen": len(issues), "added_or_refreshed": len(added), "price_failures": failed,
            "total_rows": len(load())}


def _merge_save(existing: pd.DataFrame, added: List[Dict[str, Any]]) -> None:
    fresh = pd.DataFrame(added).reindex(columns=COLUMNS)
    keep = existing[~existing.symbol.isin(fresh.symbol)] if not existing.empty else existing
    _save(pd.concat([keep, fresh], ignore_index=True) if not keep.empty else fresh)


def summarize(frame: Optional[pd.DataFrame] = None) -> Dict[str, Any]:
    frame = load() if frame is None else frame
    usable = frame.dropna(subset=["listing_gain_pct"])
    if usable.empty:
        return {"rows": len(frame), "with_outcome": 0}
    return {"rows": len(frame), "with_outcome": len(usable),
            "with_subscription": int(usable.sub_total.notna().sum()),
            "first_listing": str(usable.listing_date.min()), "last_listing": str(usable.listing_date.max()),
            "share_listed_higher": round(float((usable.listing_gain_pct > 0).mean()) * 100, 1),
            "median_listing_gain_pct": round(float(usable.listing_gain_pct.median()), 2)}


def clean_name(name: str) -> str:
    return re.sub(r"\b(limited|ltd|private|pvt)\b\.?", "", (name or "").lower()).strip()

"""Pull the NSE equity (CM) trading-holiday list from nseindia.com into SYNC_FILE.

NSE publishes the next year's list by circular in December; its holiday API serves the list for the
year in force. Synced years override the bundled ``data/nse_calendar.json`` holidays and count as
official. Special sessions (Muhurat timings) are not in the API and stay in the bundled file.
"""
import json
import logging
import os
import tempfile
from collections import defaultdict
from datetime import datetime
from typing import Any, Dict, List

import requests

from app.core.timeutil import utcnow
from app.market import calendar

log = logging.getLogger(__name__)

NSE_HOME = "https://www.nseindia.com/"
HOLIDAY_API = "https://www.nseindia.com/api/holiday-master?type=trading"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
                  "Chrome/124.0 Safari/537.36",
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "en-US,en;q=0.9",
    "Referer": "https://www.nseindia.com/resources/exchange-communication-holidays",
}


def parse_holidays(payload: Dict[str, Any]) -> Dict[str, Dict[str, str]]:
    """{year: {ISO date: name}} from the API's ``CM`` (capital market) rows."""
    years: Dict[str, Dict[str, str]] = defaultdict(dict)
    rows: List[Dict[str, Any]] = payload.get("CM") or []
    for row in rows:
        try:
            day = datetime.strptime(str(row["tradingDate"]).strip(), "%d-%b-%Y").date()
        except (KeyError, ValueError):
            continue
        name = str(row.get("description") or "Holiday").strip().rstrip("*").strip()
        years[str(day.year)][day.isoformat()] = name
    return dict(years)


def fetch_holidays(timeout: int = 10) -> Dict[str, Dict[str, str]]:
    session = requests.Session()
    session.headers.update(HEADERS)
    session.get(NSE_HOME, timeout=timeout)  # NSE APIs need the cookies set by the home page
    resp = session.get(HOLIDAY_API, timeout=timeout)
    resp.raise_for_status()
    return parse_holidays(resp.json())


def write_synced(years: Dict[str, Dict[str, str]]) -> None:
    existing = calendar._read_json(calendar.SYNC_FILE).get("years", {})
    merged = {**existing, **{y: {"holidays": h} for y, h in years.items()}}
    doc = {"source": "NSE holiday-master API (CM segment)", "synced_at": utcnow().isoformat() + "Z",
           "years": merged}
    calendar.SYNC_FILE.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=calendar.SYNC_FILE.parent, suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        json.dump(doc, fh, indent=1, sort_keys=True)
    os.replace(tmp, calendar.SYNC_FILE)
    calendar.reload()


def sync() -> Dict[str, Any]:
    years = fetch_holidays()
    if not years:
        return {"status": "empty", "years": {}}
    write_synced(years)
    return {"status": "ok", "years": {y: len(h) for y, h in sorted(years.items())}}

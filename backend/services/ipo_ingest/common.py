"""Shared helpers for IPO ingestion: one ticker rule and curated-file loading."""
import json
import re
from datetime import date
from pathlib import Path
from typing import Any, Dict, List, Optional

CURATED_DIR = Path(__file__).resolve().parents[2] / "data" / "ipo_curated"
_DATE_KEYS = ("listing_date", "issue_open", "issue_close")
_STOP_WORDS = {"LIMITED", "LTD", "PRIVATE", "PVT", "INDIA", "THE", "AND", "OF"}


def generate_ticker(company_name: str, existing_tickers: set, preferred: Optional[str] = None) -> str:
    """A unique NSE-style ticker: the preferred one when free, else the company's core words
    (max 10 chars) with a numeric suffix on collision. Adds the result to `existing_tickers`."""
    if preferred:
        candidate = re.sub(r"[^A-Z0-9&-]", "", preferred.upper())
        if candidate and candidate not in existing_tickers:
            existing_tickers.add(candidate)
            return candidate
    words = re.sub(r"[^A-Za-z0-9\s]", "", str(company_name).upper()).split()
    core = [w for w in words if w not in _STOP_WORDS] or words
    base = "".join(core)[:10] or "NEWIPO"
    ticker, idx = base, 1
    while ticker in existing_tickers:
        suffix = str(idx)
        ticker = f"{base[:10 - len(suffix)]}{suffix}"
        idx += 1
    existing_tickers.add(ticker)
    return ticker


def load_curated(name: str) -> List[Dict[str, Any]]:
    """Rows from data/ipo_curated/<name>.json with ISO dates parsed."""
    rows = json.loads((CURATED_DIR / f"{name}.json").read_text(encoding="utf-8"))["ipos"]
    for row in rows:
        for key in _DATE_KEYS:
            if isinstance(row.get(key), str):
                row[key] = date.fromisoformat(row[key])
    return rows

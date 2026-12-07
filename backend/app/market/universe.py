"""The single source of stock universes (index constituents) and symbol search.

Data comes from data/indexes.json and data/symbols.json, refreshed by scripts/fetch_indexes.py.
"""
import json
from functools import lru_cache
from typing import Dict, List, Optional

from app.core.config import DATA_DIR

DEFAULT_INDEX = "NIFTY 200"


def bare_symbol(value: str) -> str:
    """'nse:reliance.ns' -> 'RELIANCE'."""
    symbol = value.strip().upper()
    for prefix in ("NSE:", "BSE:"):
        if symbol.startswith(prefix):
            symbol = symbol[len(prefix):]
    for suffix in (".NS", ".BO"):
        if symbol.endswith(suffix):
            symbol = symbol[: -len(suffix)]
    return symbol


def normalize_symbol(value: str) -> str:
    symbol = bare_symbol(value)
    if not symbol or len(symbol) > 24 or not all(ch.isalnum() or ch in "&-." for ch in symbol):
        raise ValueError("Enter a valid NSE symbol (without the .NS suffix)")
    return symbol


@lru_cache
def indexes() -> Dict[str, List[str]]:
    path = DATA_DIR / "indexes.json"
    raw = json.loads(path.read_text(encoding="utf-8")).get("indexes", {}) if path.exists() else {}
    return {name: [bare_symbol(s) for s in symbols if not s.upper().startswith("DUMMY")]
            for name, symbols in raw.items()}


def index_names() -> List[str]:
    return list(indexes().keys())


def index_members(name: str = DEFAULT_INDEX, limit: Optional[int] = None) -> List[str]:
    members = list(dict.fromkeys(indexes().get(name, [])))
    return members[:limit] if limit else members


def all_symbols() -> List[str]:
    seen: Dict[str, None] = {}
    for members in indexes().values():
        for symbol in members:
            seen.setdefault(symbol, None)
    return list(seen)


@lru_cache
def _symbol_directory() -> Dict[str, dict]:
    path = DATA_DIR / "symbols.json"
    directory = {}
    if path.exists():
        for row in json.loads(path.read_text(encoding="utf-8")):
            directory[row["symbol"].upper()] = row
    for symbol in all_symbols():
        directory.setdefault(symbol, {"symbol": symbol, "name": symbol, "industry": ""})
    return directory


def company_name(symbol: str) -> str:
    row = _symbol_directory().get(bare_symbol(symbol))
    return row["name"] if row else bare_symbol(symbol)


def search(query: str, limit: int = 10) -> List[dict]:
    q = query.strip().upper()
    if not q:
        return []
    scored = []
    for row in _symbol_directory().values():
        symbol, name = row["symbol"].upper(), row.get("name", "").upper()
        if symbol == q:
            rank = 0
        elif symbol.startswith(q):
            rank = 1
        elif name.startswith(q):
            rank = 2
        elif q in symbol or q in name:
            rank = 3
        else:
            continue
        scored.append((rank, len(symbol), row))
    scored.sort(key=lambda item: (item[0], item[1], item[2]["symbol"]))
    return [{"symbol": r["symbol"], "name": r.get("name", r["symbol"]), "industry": r.get("industry", ""),
             "exchange": "NSE"} for _, _, r in scored[:limit]]

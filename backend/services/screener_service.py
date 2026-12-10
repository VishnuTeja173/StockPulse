"""MA-convergence screener over the shared index universe (one batched download, cached 15 min)."""
from typing import Dict, List, Optional

import pandas as pd

from app.core.cache import screener_cache
from app.domains.screener import convergence
from app.market import universe
from app.market.data_provider import batch_daily_closes


ALL_STOCKS = "ALL"


def _symbols_for(indexes: Optional[List[str]]) -> List[str]:
    if indexes and ALL_STOCKS in indexes:
        return universe.all_symbols()
    if indexes:
        chosen: Dict[str, None] = {}
        for name in indexes:
            for symbol in universe.index_members(name):
                chosen.setdefault(symbol, None)
        return list(chosen)
    return universe.index_members(universe.DEFAULT_INDEX)


def _close_panel(symbols: List[str], period: str, force_refresh: bool) -> pd.DataFrame:
    key = (period, tuple(sorted(symbols)))
    if force_refresh:
        screener_cache.delete(key)

    def load():
        data = batch_daily_closes(symbols, period=period)
        return data["Close"] if "Close" in data.columns else data

    return screener_cache.get_or_set(key, load)


def run_ma_convergence_screener(
    ma_periods: List[int],
    tolerance_pct: float = 0.05,
    price_tolerance_pct: Optional[float] = None,
    min_price: float = 50.0,
    force_refresh: bool = False,
    indexes: Optional[List[str]] = None,
) -> List[Dict]:
    """Stocks whose chosen moving averages sit within `tolerance_pct` of each other (spread =
    (highest MA - lowest MA) / lowest MA). With `price_tolerance_pct`, the price must also be within
    that distance of the MAs; None skips the price check."""
    if not ma_periods or len(ma_periods) < 2:
        raise ValueError("At least two moving averages must be provided.")
    periods = sorted(set(int(p) for p in ma_periods))
    if periods[0] < 2 or periods[-1] > 400:
        raise ValueError("Moving-average periods must be between 2 and 400.")
    symbols = _symbols_for(indexes)
    if not symbols:
        return []
    longest = periods[-1]
    # Two years: enough for the 200-day average's slope and the 52-week high behind the analysis.
    close_data = _close_panel(symbols, "2y", force_refresh)

    results = []
    for symbol in symbols:
        ticker = f"{symbol}.NS"
        if ticker not in close_data.columns:
            continue
        close = close_data[ticker].dropna()
        if len(close) < longest:
            continue
        price = float(close.iloc[-1])
        if price < min_price:
            continue
        ma_values = {p: float(close.rolling(p).mean().iloc[-1]) for p in periods}
        hi, lo = max(ma_values.values()), min(ma_values.values())
        avg = sum(ma_values.values()) / len(ma_values)
        spread = (hi - lo) / lo
        price_diff = (price - avg) / avg
        near_price = price_tolerance_pct is None or (
            abs(price_diff) <= price_tolerance_pct
            and lo * (1 - price_tolerance_pct) <= price <= hi * (1 + price_tolerance_pct))
        if spread <= tolerance_pct and near_price:
            try:
                analysis = convergence.analyze(close)
            except Exception:  # noqa: BLE001 - the screen still works without the analysis
                analysis = None
            results.append({
                "symbol": symbol,
                "company_name": universe.company_name(symbol),
                "current_price": round(price, 2),
                "mas": {f"ma{p}": round(v, 2) for p, v in ma_values.items()},
                "diff_pct": round(spread * 100, 2),
                "price_diff_pct": round(price_diff * 100, 2),
                "avg_ma": round(avg, 2),
                "analysis": analysis,
            })
    return sorted(results, key=lambda row: row["diff_pct"])

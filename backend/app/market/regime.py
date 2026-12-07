"""The one live market regime (NIFTY 50 trend + India VIX), shared by the dashboard,
the trading risk gate and IPO momentum (Engine B).

The pure classifier lives in services.momentum.market_regime.compute_market_regime so
historical (point-in-time) and live evaluations use identical rules.
"""
import logging
from datetime import date
from typing import Any, Dict

import yfinance as yf

from app.core.cache import Cache
from app.market import calendar
from app.market.data_provider import index_quote
from services.momentum.market_regime import compute_market_regime

log = logging.getLogger("stockpulse.regime")
_regime_cache = Cache(maxsize=4, ttl=900)

PULSE_INDICES = {"NIFTY 50": "^NSEI", "NIFTY BANK": "^NSEBANK", "INDIA VIX": "^INDIAVIX"}


def _live_regime() -> Dict[str, Any]:
    today = date.today().isoformat()
    try:
        nifty = yf.Ticker("^NSEI").history(period="3mo", interval="1d")
        vix = yf.Ticker("^INDIAVIX").history(period="5d", interval="1d")
        if nifty is not None and len(nifty) >= 22:
            closes = nifty["Close"]
            last = float(closes.iloc[-1])

            def ret(n: int) -> float:
                return round((last / float(closes.iloc[-1 - n]) - 1) * 100, 2) if len(closes) > n else 0.0

            high = float(closes.max())
            regime = compute_market_regime(
                decision_date=today,
                nifty_1d=ret(1), nifty_5d=ret(5), nifty_20d=ret(20),
                nifty_60d=round((last / float(closes.iloc[0]) - 1) * 100, 2),
                india_vix=round(float(vix["Close"].iloc[-1]), 2) if vix is not None and not vix.empty else None,
                market_dd=round((last - high) / high * 100, 2) if high else 0.0,
            ).to_dict()
            regime["live"] = True
            return regime
    except Exception as exc:
        log.info("Live regime unavailable, using NEUTRAL: %s", exc)
    regime = compute_market_regime(decision_date=today).to_dict()
    regime["live"] = False
    return regime


def current_market_regime() -> Dict[str, Any]:
    """Live regime, cached for 15 minutes. Never raises."""
    return _regime_cache.get_or_set("regime", _live_regime)


def market_pulse() -> Dict[str, Any]:
    """Indices, regime and market status for the dashboard strip."""
    indices = []
    for name, ticker in PULSE_INDICES.items():
        q = index_quote(ticker)
        indices.append({"name": name, "ticker": ticker, "price": q["price"] if q else None,
                        "change_percent": q["change_percent"] if q else None})
    regime = current_market_regime()
    return {"indices": indices, "regime": regime.get("market_regime", "NEUTRAL"),
            "regime_score": regime.get("regime_score"), "regime_detail": regime,
            "market": calendar.market_status()}

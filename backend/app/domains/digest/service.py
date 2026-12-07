"""Portfolio digest: per-holding quote, P&L, news and an AI summary, built concurrently."""
from concurrent.futures import ThreadPoolExecutor
from typing import List

from app.core.cache import Cache
from app.market import data_provider, universe
from app.news.service import get_stock_news, moving_flag
from services.ai_service import summarize_news_sync

digest_cache = Cache(maxsize=200, ttl=1800)
_pool = ThreadPoolExecutor(max_workers=6, thread_name_prefix="digest")


def _one(holding: dict) -> dict:
    symbol = universe.bare_symbol(holding["symbol"])
    name = holding.get("company_name") or universe.company_name(symbol)
    buy, qty = float(holding["buy_price"]), int(holding["quantity"])
    try:
        quote = data_provider.quote(symbol)
        price = float(quote.get("current_price") or 0) or buy
        news = get_stock_news(symbol, name)
        summary = summarize_news_sync(symbol=symbol, company_name=name, news_items=news, buy_price=buy,
                                      current_price=price, quantity=qty)
        return {
            "symbol": symbol, "company_name": name, "buy_price": buy, "current_price": price, "quantity": qty,
            "pnl": round((price - buy) * qty, 2), "pnl_percent": round((price - buy) / buy * 100, 2) if buy else 0,
            "change_percent": round(float(quote.get("change_percent") or 0), 2),
            "moving": moving_flag(quote.get("change_percent")),
            "week52_high": quote.get("week52_high", 0), "week52_low": quote.get("week52_low", 0),
            "news_count": len(news), "news_items": news[:3], "ai_summary": summary,
            "sentiment": summary.get("sentiment", "neutral"), "action": summary.get("action", "HOLD"),
        }
    except Exception:
        return {
            "symbol": symbol, "company_name": name, "buy_price": buy, "current_price": buy, "quantity": qty,
            "pnl": 0, "pnl_percent": 0, "change_percent": 0, "moving": False, "week52_high": 0, "week52_low": 0,
            "news_count": 0, "news_items": [],
            "ai_summary": {"summary": "Could not load data for this holding right now.", "sentiment": "neutral",
                           "action": "HOLD", "impact": "Unknown", "key_point": "", "risk_level": "medium"},
            "sentiment": "neutral", "action": "HOLD", "error": "data_unavailable",
        }


def build_digest(holdings: List[dict]) -> dict:
    results = list(_pool.map(_one, holdings))
    total_value = sum(r["current_price"] * r["quantity"] for r in results)
    total_cost = sum(r["buy_price"] * r["quantity"] for r in results)
    return {"digest": results, "total_stocks": len(results),
            "summary": {"value": round(total_value, 2), "cost": round(total_cost, 2),
                        "pnl": round(total_value - total_cost, 2),
                        "pnl_percent": round((total_value - total_cost) / total_cost * 100, 2) if total_cost else 0}}


def cached_digest(user_id: int, holdings: List[dict], force: bool = False) -> dict:
    key = (user_id, tuple(sorted((h["symbol"], h["buy_price"], h["quantity"]) for h in holdings)))
    if force:
        digest_cache.delete(key)
    return digest_cache.get_or_set(key, lambda: build_digest(holdings))

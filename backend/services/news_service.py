"""Compatibility wrapper over app.news.service (the single news fetcher)."""
from typing import List

from app.news.service import get_stock_news as _get_stock_news


def get_stock_news(symbol: str, company_name: str = "") -> List[dict]:
    return _get_stock_news(symbol, company_name)

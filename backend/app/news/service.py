"""The single news fetcher (Google News RSS) with de-duplication and event tagging."""
import logging
import re
from typing import Dict, List, Optional
from urllib.parse import quote_plus

import feedparser
import requests

from app.core.cache import news_cache
from app.market.universe import bare_symbol

log = logging.getLogger("stockpulse.news")
RSS_ROOT = "https://news.google.com/rss/search"
MOVING_THRESHOLD_PCT = 3.0

# Keyword tagger tuned for Indian equity news.
TAG_RULES = {
    "results": r"\b(q[1-4]|quarterly|results?|earnings|profit|revenue|net income|ebitda|margin)\b",
    "order_win": r"\b(order|contract|bags|wins|secures|awarded|deal worth|loi)\b",
    "block_deal": r"\b(block deal|bulk deal|stake sale|offloads?|promoter (buys|sells)|ofs)\b",
    "regulatory": r"\b(sebi|rbi|penalty|probe|show[- ]cause|court|nclt|tribunal|raid|ed |cbi|lawsuit|fine)\b",
    "rating": r"\b(upgrade|downgrade|target price|rating|buy call|sell call|overweight|underweight|brokerage)\b",
    "corporate_action": r"\b(dividend|bonus|split|buyback|rights issue|record date)\b",
    "mna": r"\b(acquire|acquisition|merger|amalgamation|takeover|demerger|joint venture)\b",
    "management": r"\b(ceo|md |managing director|resigns?|appoint(s|ed)|chairman|cfo)\b",
    "ipo": r"\b(ipo|listing|gmp|subscription|anchor)\b",
}
_TAG_PATTERNS = {tag: re.compile(pattern, re.IGNORECASE) for tag, pattern in TAG_RULES.items()}


def tag_headline(text: str) -> List[str]:
    return [tag for tag, pattern in _TAG_PATTERNS.items() if pattern.search(text or "")]


def _normalise_title(title: str) -> str:
    # Google News appends " - Publisher"; strip it and punctuation for de-duplication.
    base = re.sub(r"\s+-\s+[^-]+$", "", title or "")
    return re.sub(r"[^a-z0-9 ]", "", base.lower()).strip()


def _parse_feed(url: str, timeout: float = 8.0):
    response = requests.get(url, timeout=timeout, headers={"User-Agent": "Mozilla/5.0 (StockPulse news)"})
    response.raise_for_status()
    return feedparser.parse(response.content)


def fetch_rss(queries: List[str], limit: int = 10, per_feed: int = 8, channel: str = "news") -> List[Dict]:
    """Fetch several Google News queries, de-duplicated by normalised headline."""
    seen, items = set(), []
    for query in queries:
        url = f"{RSS_ROOT}?q={quote_plus(query)}&hl=en-IN&gl=IN&ceid=IN:en"
        try:
            feed = _parse_feed(url)
        except Exception as exc:
            log.info("News feed failed for %r: %s", query, type(exc).__name__)
            continue
        for entry in feed.entries[:per_feed]:
            title = (entry.get("title") or "").strip()
            key = _normalise_title(title)
            if not title or key in seen:
                continue
            seen.add(key)
            source = (entry.get("source") or {}).get("title") if isinstance(entry.get("source"), dict) else None
            items.append({
                "title": title,
                "link": entry.get("link", ""),
                "published": entry.get("published", ""),
                "source": source or feed.feed.get("title", "Google News"),
                "summary": re.sub(r"<[^>]+>", "", entry.get("summary") or "")[:240],
                "tags": tag_headline(title),
                "channel": channel,
            })
            if len(items) >= limit:
                return items
    return items


def get_stock_news(symbol: str, company_name: str = "", limit: int = 8) -> List[Dict]:
    """Recent news for an NSE stock (cached 15 minutes)."""
    clean = bare_symbol(symbol)
    name = (company_name or "").strip()
    query = name if name and name.upper() != clean else clean
    key = ("stock", clean, query.lower(), limit)

    def load():
        return fetch_rss([f"{query} stock NSE", f"{clean} share price", f"{query} India"], limit=limit, per_feed=6)

    return news_cache.get_or_set(key, load)


def moving_flag(change_percent: Optional[float]) -> bool:
    """The skill's MOVING badge: at least 3% from the previous close."""
    return change_percent is not None and abs(change_percent) >= MOVING_THRESHOLD_PCT

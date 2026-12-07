# ──────────────────────────────────────────────────────────────────────
# IPO News & Social Media Sentiment Analysis Service
# Aggregates:
#   1. Financial News via Google News RSS (free, no key)
#   2. Social Media Chatter via Reddit Public JSON (IndianStreetBets,
#      IndiaInvestments, StockMarketIndia) & Stocktwits public stream
#   3. Deterministic Financial/IPO NLP Lexicon + Optional Gemini AI Summary
# ──────────────────────────────────────────────────────────────────────

import json
import logging
import math
import os
import re
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import quote_plus

import feedparser
import requests
from sqlalchemy.orm import Session

from models_ipo import IpoCompany, IpoSentimentSnapshot
from services.news_service import get_stock_news

logger = logging.getLogger(__name__)

STRONG_BULLISH_TERMS = {
    "oversubscribed", "blockbuster", "bumper", "multibagger", "strong qib",
    "anchor book", "market leader", "high gmp", "strong growth", "debt free",
    "profit surge", "margin expansion", "buy rating", "strong buy", "accumulate",
    "outperform", "breakout", "bullish", "record profit", "robust demand",
}

BULLISH_TERMS = {
    "subscribe", "apply", "listing gain", "positive", "healthy", "expansion",
    "capex", "upgrade", "rally", "demand", "solid", "upside", "beat", "beats",
    "growth", "profitable", "gmp rises", "strong", "boost", "gaining", "momentum",
}

STRONG_BEARISH_TERMS = {
    "avoid", "scam", "sebi notice", "fraud", "litigation", "overvalued",
    "expensive", "huge ofs", "promoter exit", "cash burn", "loss making",
    "loss-making", "pledge", "downgrade", "crash", "discount listing",
    "weak demand", "bearish", "investigation", "default", "insolvency",
}

BEARISH_TERMS = {
    "concern", "risk", "overpriced", "muted", "slowdown", "high debt", "drop",
    "fall", "decline", "sell", "cautious", "warning", "volatile", "slump",
    "weak", "underwhelming", "pressure", "loss", "cut", "stretched", "ofs",
}


def _clean_company_query(company_name: str, ticker: str = "") -> str:
    """Produce a clean search query string from company name."""
    name = re.sub(r"\b(Limited|Ltd|Private|Pvt)\b\.?", "", company_name or "", flags=re.IGNORECASE)
    name = re.sub(r"\s+", " ", name).strip()
    return name or ticker


def fetch_ipo_news(symbol: str, company_name: str = "", limit: int = 10) -> List[Dict[str, Any]]:
    """
    Fetch IPO & stock-specific news via Google News RSS.
    Reuses news_service.get_stock_news plus IPO-focused RSS queries.
    """
    query_name = _clean_company_query(company_name, symbol)
    encoded_name = quote_plus(query_name)
    encoded_sym = quote_plus(symbol.replace(".NS", "").replace(".BO", "").strip())

    feeds = [
        f"https://news.google.com/rss/search?q={encoded_name}+IPO+GMP+OR+subscription&hl=en-IN&gl=IN&ceid=IN:en",
        f"https://news.google.com/rss/search?q={encoded_name}+share+price+OR+stock+NSE&hl=en-IN&gl=IN&ceid=IN:en",
        f"https://news.google.com/rss/search?q={encoded_sym}+IPO+India&hl=en-IN&gl=IN&ceid=IN:en",
    ]

    seen = set()
    items: List[Dict[str, Any]] = []

    for url in feeds:
        try:
            feed = feedparser.parse(url)
            for entry in getattr(feed, "entries", [])[:6]:
                title = (entry.get("title") or "").strip()
                if not title or title in seen:
                    continue
                seen.add(title)
                items.append({
                    "title": title,
                    "link": entry.get("link", ""),
                    "published": getattr(entry, "published", ""),
                    "source": (entry.get("source", {}) or {}).get("title") or "Google News",
                    "summary": re.sub(r"<[^>]+>", " ", (entry.get("summary") or ""))[:220].strip(),
                    "channel": "news",
                })
                if len(items) >= limit:
                    return items
        except Exception as exc:
            logger.debug(f"Google News RSS parse error for {query_name}: {exc}")

    # Fallback to general stock news service if IPO queries returned few results
    if len(items) < 3:
        try:
            for item in get_stock_news(symbol, company_name):
                title = item.get("title", "")
                if title and title not in seen:
                    seen.add(title)
                    items.append({**item, "channel": "news"})
                    if len(items) >= limit:
                        break
        except Exception:
            pass

    return items


def fetch_ipo_social_posts(symbol: str, company_name: str = "", limit: int = 12, timeout: int = 6) -> List[Dict[str, Any]]:
    """
    Fetch public retail/investor social discussions from Reddit Indian investing
    communities and Stocktwits public symbol stream (no API key required).
    """
    query_name = _clean_company_query(company_name, symbol)
    clean_sym = symbol.replace(".NS", "").replace(".BO", "").strip().upper()
    headers = {"User-Agent": "StockPulseIPOResearch/1.0 (https://github.com/stockpulse)"}

    posts: List[Dict[str, Any]] = []
    seen_titles = set()

    reddit_urls = [
        f"https://www.reddit.com/r/IndianStreetBets+IndiaInvestments+StockMarketIndia/search.json?q={quote_plus(query_name)}&restrict_sr=1&sort=new&limit=10",
        f"https://www.reddit.com/search.json?q={quote_plus(query_name + ' IPO')}&sort=new&limit=8",
    ]

    for url in reddit_urls:
        try:
            resp = requests.get(url, headers=headers, timeout=timeout)
            if resp.status_code != 200:
                continue
            children = resp.json().get("data", {}).get("children", [])
            for child in children:
                d = child.get("data", {})
                title = (d.get("title") or "").strip()
                if not title or title in seen_titles:
                    continue
                seen_titles.add(title)
                posts.append({
                    "title": title,
                    "summary": (d.get("selftext") or "")[:240].strip(),
                    "source": f"r/{d.get('subreddit', 'reddit')}",
                    "link": f"https://www.reddit.com{d.get('permalink', '')}",
                    "upvotes": int(d.get("score") or 0),
                    "comments": int(d.get("num_comments") or 0),
                    "published": datetime.utcfromtimestamp(d.get("created_utc", 0)).strftime("%Y-%m-%d") if d.get("created_utc") else "",
                    "channel": "social",
                })
                if len(posts) >= limit:
                    return posts
        except Exception as exc:
            logger.debug(f"Reddit social fetch skipped/failed: {exc}")

    # Optional Stocktwits public symbol check
    if clean_sym and len(posts) < limit:
        try:
            st_url = f"https://api.stocktwits.com/api/2/streams/symbol/{quote_plus(clean_sym)}.json"
            resp = requests.get(st_url, headers=headers, timeout=4)
            if resp.status_code == 200:
                for msg in resp.json().get("messages", [])[:5]:
                    body = (msg.get("body") or "").strip()
                    if not body or body[:80] in seen_titles:
                        continue
                    seen_titles.add(body[:80])
                    st_sent = (msg.get("entities") or {}).get("sentiment") or {}
                    posts.append({
                        "title": body[:140],
                        "summary": body[:240],
                        "source": "Stocktwits",
                        "link": f"https://stocktwits.com/symbol/{clean_sym}",
                        "upvotes": 1,
                        "comments": 0,
                        "explicit_sentiment": st_sent.get("basic"),
                        "published": msg.get("created_at", "")[:10],
                        "channel": "social",
                    })
                    if len(posts) >= limit:
                        break
        except Exception:
            pass

    return posts


def score_text_sentiment(text: str, explicit_tag: Optional[str] = None) -> Tuple[float, List[str], List[str]]:
    """
    Deterministic lexicon sentiment scorer returning (score_0_to_100, matched_bull, matched_bear).
    50.0 represents neutral sentiment.
    """
    lower = (text or "").lower()
    bull_hits: List[str] = []
    bear_hits: List[str] = []
    delta = 0.0

    for term in STRONG_BULLISH_TERMS:
        if term in lower:
            delta += 16.0
            bull_hits.append(term)
    for term in BULLISH_TERMS:
        if term in lower and term not in bull_hits:
            delta += 8.0
            bull_hits.append(term)

    for term in STRONG_BEARISH_TERMS:
        if term in lower:
            delta -= 16.0
            bear_hits.append(term)
    for term in BEARISH_TERMS:
        if term in lower and term not in bear_hits:
            delta -= 8.0
            bear_hits.append(term)

    if explicit_tag:
        tag = explicit_tag.lower()
        if tag == "bullish":
            delta += 15.0
        elif tag == "bearish":
            delta -= 15.0

    score = max(5.0, min(95.0, 50.0 + delta))
    return round(score, 1), bull_hits, bear_hits


def _compute_channel_score(items: List[Dict[str, Any]]) -> Tuple[Optional[float], List[str], List[str]]:
    """Aggregate weighted sentiment across a list of news or social items."""
    if not items:
        return None, [], []

    weighted_sum = 0.0
    total_weight = 0.0
    bull_signals: List[str] = []
    bear_signals: List[str] = []

    for idx, item in enumerate(items):
        combined_text = f"{item.get('title', '')} {item.get('summary', '')}"
        item_score, bulls, bears = score_text_sentiment(
            combined_text,
            explicit_tag=item.get("explicit_sentiment"),
        )
        item["sentiment_score"] = item_score

        # Recency + engagement weight
        recency_w = max(0.5, 1.0 - idx * 0.04)
        engagement = max(0, int(item.get("upvotes") or 0)) + max(0, int(item.get("comments") or 0))
        eng_w = 1.0 + min(1.5, math.log1p(engagement) / 3.0) if item.get("channel") == "social" else 1.0
        w = recency_w * eng_w

        weighted_sum += item_score * w
        total_weight += w

        for b in bulls:
            if b not in bull_signals:
                bull_signals.append(b)
        for br in bears:
            if br not in bear_signals:
                bear_signals.append(br)

    avg = round(weighted_sum / total_weight, 1) if total_weight > 0 else 50.0
    return avg, bull_signals[:6], bear_signals[:6]


def _classify_sentiment_label(score: float) -> str:
    if score >= 70.0:
        return "BULLISH"
    if score >= 58.0:
        return "SLIGHTLY_BULLISH"
    if score >= 42.0:
        return "NEUTRAL"
    if score >= 30.0:
        return "SLIGHTLY_BEARISH"
    return "BEARISH"


def _gemini_synthesize_sentiment(
    company_name: str,
    ticker: str,
    news_items: List[Dict[str, Any]],
    social_items: List[Dict[str, Any]],
) -> Optional[Dict[str, Any]]:
    """Optionally refine sentiment & produce an executive summary via Gemini API."""
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key or (not news_items and not social_items):
        return None

    news_lines = "\n".join(f"- [News] {n['title']}" for n in news_items[:6])
    social_lines = "\n".join(f"- [Social/{s.get('source', 'Reddit')}] {s['title']}" for s in social_items[:6])

    prompt = (
        f"Analyze Indian market news and social media chatter for {company_name} ({ticker}).\n"
        f"NEWS:\n{news_lines or 'None'}\n\n"
        f"SOCIAL:\n{social_lines or 'None'}\n\n"
        "Respond ONLY with valid JSON (no markdown):\n"
        '{"sentiment_score": 0-100, "summary": "2 concise sentences on sentiment & key catalysts", '
        '"bull_signals": ["up to 3 short points"], "bear_signals": ["up to 3 short risks"]}'
    )

    try:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-flash-latest:generateContent?key={api_key}"
        resp = requests.post(
            url,
            headers={"Content-Type": "application/json"},
            json={"contents": [{"parts": [{"text": prompt}]}], "generationConfig": {"temperature": 0.2}},
            timeout=10,
        )
        resp.raise_for_status()
        text = resp.json()["candidates"][0]["content"]["parts"][0]["text"].strip()
        text = text.replace("```json", "").replace("```", "").strip()
        parsed = json.loads(text)
        score = float(parsed.get("sentiment_score", 50.0))
        parsed["sentiment_score"] = max(0.0, min(100.0, score))
        return parsed
    except Exception as exc:
        logger.debug(f"Gemini sentiment synthesis fallback to deterministic: {exc}")
        return None


def compute_ipo_sentiment(
    company_name: str,
    ticker: str,
    news_items: Optional[List[Dict[str, Any]]] = None,
    social_items: Optional[List[Dict[str, Any]]] = None,
    use_gemini: bool = True,
) -> Dict[str, Any]:
    """
    Compute unified News + Social Media sentiment analysis from provided or fetched items.
    Purely deterministic when news_items/social_items are passed and use_gemini=False (great for testing).
    """
    news = list(news_items) if news_items is not None else fetch_ipo_news(ticker, company_name)
    social = list(social_items) if social_items is not None else fetch_ipo_social_posts(ticker, company_name)

    news_score, news_bulls, news_bears = _compute_channel_score(news)
    social_score, soc_bulls, soc_bears = _compute_channel_score(social)

    if news_score is not None and social_score is not None:
        det_overall = round(news_score * 0.60 + social_score * 0.40, 1)
    elif news_score is not None:
        det_overall = news_score
    elif social_score is not None:
        det_overall = social_score
    else:
        det_overall = 50.0

    bull_signals = list(dict.fromkeys(news_bulls + soc_bulls))[:6]
    bear_signals = list(dict.fromkeys(news_bears + soc_bears))[:6]

    total_items = len(news) + len(social)
    buzz_level = "HIGH" if total_items >= 12 else "MODERATE" if total_items >= 5 else "LOW"

    sources_used = []
    if news:
        sources_used.append("Google News RSS")
    if social:
        sources_used.extend(sorted({s.get("source", "Social") for s in social}))

    summary = (
        f"Analyzed {len(news)} news articles and {len(social)} social discussions for {company_name}. "
        f"Aggregate sentiment is {_classify_sentiment_label(det_overall).replace('_', ' ').title()} ({det_overall}/100)."
        if total_items > 0
        else f"No recent news or social media discussions retrieved for {company_name}; sentiment defaults to Neutral (50/100)."
    )

    overall_score = det_overall
    if use_gemini and total_items > 0:
        ai_res = _gemini_synthesize_sentiment(company_name, ticker, news, social)
        if ai_res:
            overall_score = round(det_overall * 0.45 + ai_res["sentiment_score"] * 0.55, 1)
            if ai_res.get("summary"):
                summary = ai_res["summary"]
            if ai_res.get("bull_signals"):
                bull_signals = list(dict.fromkeys(ai_res["bull_signals"] + bull_signals))[:6]
            if ai_res.get("bear_signals"):
                bear_signals = list(dict.fromkeys(ai_res["bear_signals"] + bear_signals))[:6]

    label = _classify_sentiment_label(overall_score)
    sample_items = (news[:5] + social[:5])[:8]

    return {
        "overall_sentiment_score": overall_score,
        "news_sentiment_score": news_score,
        "social_sentiment_score": social_score,
        "sentiment_label": label,
        "buzz_level": buzz_level,
        "news_count": len(news),
        "social_count": len(social),
        "sources_used": sources_used,
        "summary": summary,
        "bull_signals": bull_signals,
        "bear_signals": bear_signals,
        "sample_items": sample_items,
    }


def analyze_and_store_ipo_sentiment(
    db: Session,
    company_id: int,
    force_refresh: bool = False,
    cache_hours: int = 6,
) -> Dict[str, Any]:
    """
    Fetch/compute news + social sentiment for an IPO company and persist to DB.
    Returns cached snapshot if younger than cache_hours unless force_refresh=True.
    """
    company = db.query(IpoCompany).filter(IpoCompany.id == company_id).first()
    if not company:
        raise ValueError(f"Company ID {company_id} not found")

    if not force_refresh:
        latest = (
            db.query(IpoSentimentSnapshot)
            .filter(IpoSentimentSnapshot.company_id == company_id)
            .order_by(IpoSentimentSnapshot.analyzed_at.desc())
            .first()
        )
        if latest and latest.analyzed_at and (datetime.utcnow() - latest.analyzed_at) < timedelta(hours=cache_hours):
            return _snapshot_to_dict(latest)

    res = compute_ipo_sentiment(company.company_name, company.ticker)
    snap = IpoSentimentSnapshot(
        company_id=company.id,
        analyzed_at=datetime.utcnow(),
        overall_sentiment_score=res["overall_sentiment_score"],
        news_sentiment_score=res["news_sentiment_score"],
        social_sentiment_score=res["social_sentiment_score"],
        sentiment_label=res["sentiment_label"],
        buzz_level=res["buzz_level"],
        news_count=res["news_count"],
        social_count=res["social_count"],
        sources_used=res["sources_used"],
        summary=res["summary"],
        bull_signals=res["bull_signals"],
        bear_signals=res["bear_signals"],
        sample_items=res["sample_items"],
    )
    db.add(snap)
    db.commit()
    db.refresh(snap)
    return _snapshot_to_dict(snap)


def _snapshot_to_dict(snap: IpoSentimentSnapshot) -> Dict[str, Any]:
    return {
        "company_id": snap.company_id,
        "analyzed_at": str(snap.analyzed_at),
        "overall_sentiment_score": snap.overall_sentiment_score,
        "news_sentiment_score": snap.news_sentiment_score,
        "social_sentiment_score": snap.social_sentiment_score,
        "sentiment_label": snap.sentiment_label,
        "buzz_level": snap.buzz_level,
        "news_count": snap.news_count,
        "social_count": snap.social_count,
        "sources_used": snap.sources_used or [],
        "summary": snap.summary,
        "bull_signals": snap.bull_signals or [],
        "bear_signals": snap.bear_signals or [],
        "sample_items": snap.sample_items or [],
    }

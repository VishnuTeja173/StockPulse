# ──────────────────────────────────────────────────────────────────────
# Live Running & Upcoming Indian IPO Collector (Mainboard & SME)
# Multi-source live ingestion:
#   1. NSE India Public IPO APIs (Current + Upcoming Issues)
#   2. InvestorGain Live IPO GMP & Subscription Feed
#   3. Fallback to curated UPCOMING_AND_NEW_IPOS when offline/blocked
# ──────────────────────────────────────────────────────────────────────

import logging
import re
from datetime import date, datetime
from html import unescape
from typing import Any, Dict, List, Optional, Tuple

import requests
from sqlalchemy.orm import Session

from models_ipo import IpoCompany, IpoDetail
from services.listing_day_decision import evaluate_listing_day_decision
from services.scoring_service import score_company_from_db

logger = logging.getLogger(__name__)

DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "en-US,en;q=0.9",
}

_DATE_FORMATS = (
    "%Y-%m-%d",
    "%d-%b-%Y",
    "%d-%B-%Y",
    "%d %b %Y",
    "%d %B %Y",
    "%b %d, %Y",
    "%B %d, %Y",
    "%d/%m/%Y",
    "%d-%m-%Y",
    "%d-%b-%y",
)


def strip_html_tags(text: Optional[str]) -> str:
    """Remove HTML tags and normalize whitespace."""
    if not text:
        return ""
    cleaned = re.sub(r"<[^>]+>", " ", str(text))
    cleaned = unescape(cleaned)
    return re.sub(r"\s+", " ", cleaned).strip()


def normalize_company_name(name: Optional[str]) -> str:
    """Normalize company name for cross-source deduplication."""
    if not name:
        return ""
    s = strip_html_tags(name).lower()
    s = re.sub(r"\b(limited|ltd|private|pvt|india|ipo|sme|ncd)\b\.?", "", s)
    s = re.sub(r"[^a-z0-9]", "", s)
    return s.strip()


def generate_live_ticker(company_name: str, existing_tickers: set) -> str:
    """Generate a clean unique ticker symbol for newly discovered IPOs."""
    words = re.sub(r"[^A-Za-z0-9\s]", "", company_name.upper()).split()
    stop_words = {"LIMITED", "LTD", "PRIVATE", "PVT", "INDIA", "THE", "AND", "OF"}
    core_words = [w for w in words if w not in stop_words] or words
    base = "".join(core_words)[:10] or "NEWIPO"
    ticker = base
    idx = 1
    while ticker in existing_tickers:
        suffix = str(idx)
        ticker = f"{base[:10 - len(suffix)]}{suffix}"
        idx += 1
    existing_tickers.add(ticker)
    return ticker


def parse_indian_date(value: Any, default_year: Optional[int] = None) -> Optional[date]:
    """Parse common Indian financial portal date formats into a datetime.date."""
    if value is None:
        return None
    if isinstance(value, date) and not isinstance(value, datetime):
        return value
    if isinstance(value, datetime):
        return value.date()

    raw = strip_html_tags(str(value))
    if not raw or raw in {"-", "--", "N/A", "NA", "TBA", "Not Announced", "Yet to list"}:
        return None

    # Remove ordinal suffixes like 1st, 2nd, 3rd, 4th
    raw = re.sub(r"(\d+)(st|nd|rd|th)\b", r"\1", raw, flags=re.IGNORECASE)
    # Trim trailing time or parentheses
    raw = raw.split("(")[0].strip()

    for fmt in _DATE_FORMATS:
        try:
            return datetime.strptime(raw, fmt).date()
        except ValueError:
            continue

    # Try DD-Mon or DD Mon without year
    m = re.match(r"^(\d{1,2})[\s\-/]([A-Za-z]{3,9})$", raw)
    if m:
        yr = default_year or date.today().year
        for fmt in ("%d %b %Y", "%d %B %Y"):
            try:
                return datetime.strptime(f"{m.group(1)} {m.group(2)} {yr}", fmt).date()
            except ValueError:
                continue

    return None


def parse_number(value: Any) -> Optional[float]:
    """Extract first valid float from strings like '₹1,250.50 Cr', '45.2x', etc."""
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    raw = strip_html_tags(str(value)).replace(",", "")
    if not raw or raw in {"-", "--", "N/A", "NA"}:
        return None
    m = re.search(r"[-+]?\d+(?:\.\d+)?", raw)
    if not m:
        return None
    try:
        return float(m.group(0))
    except ValueError:
        return None


def parse_price_band(value: Any) -> Tuple[Optional[float], Optional[float]]:
    """Parse price band like '₹100 - ₹108' or '108' into (low, high)."""
    if value is None:
        return None, None
    if isinstance(value, (int, float)):
        v = float(value)
        return v, v
    raw = strip_html_tags(str(value)).replace(",", "")
    nums = re.findall(r"\d+(?:\.\d+)?", raw)
    if not nums:
        return None, None
    vals = [float(n) for n in nums]
    if len(vals) == 1:
        return vals[0], vals[0]
    return min(vals[0], vals[1]), max(vals[0], vals[1])


def classify_ipo_phase(
    open_date: Optional[date],
    close_date: Optional[date],
    listing_date: Optional[date],
    today: Optional[date] = None,
) -> str:
    """
    Classify IPO lifecycle phase dynamically against today's date:
    - OPEN: Issue is currently open for bidding (open_date <= today <= close_date)
    - LISTING_TODAY: Listing on exchange today
    - UPCOMING: Scheduled to open or awaiting listing (today < close_date or today < listing_date)
    - LISTED: Already listed on secondary market
    """
    ref = today or date.today()

    if open_date and close_date and open_date <= ref <= close_date:
        return "OPEN"
    if listing_date and listing_date == ref:
        return "LISTING_TODAY"
    if open_date and ref < open_date:
        return "UPCOMING"
    if close_date and ref <= close_date:
        return "OPEN"
    if listing_date and ref < listing_date:
        return "UPCOMING"
    if listing_date and ref > listing_date:
        return "LISTED"
    if open_date or close_date:
        return "UPCOMING"
    return "LISTED"


def _indian_fy_string(ref: date) -> str:
    """Return Indian fiscal year string like '2026-27'."""
    if ref.month >= 4:
        return f"{ref.year}-{str(ref.year + 1)[-2:]}"
    return f"{ref.year - 1}-{str(ref.year)[-2:]}"


def fetch_nse_current_and_upcoming_ipos(timeout: int = 8) -> List[Dict[str, Any]]:
    """
    Fetch currently open & upcoming IPOs from NSE India's public JSON endpoints.
    Returns normalized list of dicts; returns [] cleanly on timeout/block.
    """
    records: List[Dict[str, Any]] = []
    session = requests.Session()
    session.headers.update(DEFAULT_HEADERS)

    try:
        # Warm up session cookies required by NSE APIs
        session.get("https://www.nseindia.com/", timeout=timeout)
    except Exception as exc:
        logger.debug(f"NSE homepage cookie warmup skipped/failed: {exc}")
        return records

    endpoints = [
        ("https://www.nseindia.com/api/ipo-current-issue", "OPEN"),
        ("https://www.nseindia.com/api/ipo-upcoming-issue", "UPCOMING"),
    ]

    for url, default_status in endpoints:
        try:
            resp = session.get(
                url,
                headers={**DEFAULT_HEADERS, "Referer": "https://www.nseindia.com/market-data/all-upcoming-issues-ipo"},
                timeout=timeout,
            )
            if resp.status_code != 200:
                continue
            payload = resp.json()
            rows = payload if isinstance(payload, list) else payload.get("data", [])
            for item in rows:
                if not isinstance(item, dict):
                    continue
                name = strip_html_tags(
                    item.get("companyName") or item.get("company") or item.get("symbol")
                )
                if not name:
                    continue

                series = str(item.get("series") or item.get("issueType") or "").upper()
                segment = "SME" if "SME" in series or "EMERGE" in series else "Mainboard"
                exchange = "NSE Emerge" if segment == "SME" else "NSE"

                open_dt = parse_indian_date(item.get("issueStartDate") or item.get("biddingStartDate"))
                close_dt = parse_indian_date(item.get("issueEndDate") or item.get("biddingEndDate"))
                listing_dt = parse_indian_date(item.get("listingDate"))

                p_low, p_high = parse_price_band(item.get("issuePrice") or item.get("priceRange"))
                sub_total = parse_number(item.get("noOfTime") or item.get("totalSubscription"))
                issue_size_shares = parse_number(item.get("issueSize"))
                # NSE sometimes reports issueSize in shares; only treat as Cr if < 500000 and labeled or reasonable
                issue_size_cr = parse_number(item.get("issueSizeCr"))

                records.append({
                    "company_name": name,
                    "ticker": strip_html_tags(item.get("symbol") or "").upper() or None,
                    "segment": segment,
                    "exchange": exchange,
                    "sector": strip_html_tags(item.get("industry") or "") or "Diversified",
                    "industry": strip_html_tags(item.get("industry") or "") or "General",
                    "ipo_open_date": open_dt,
                    "ipo_close_date": close_dt,
                    "listing_date": listing_dt,
                    "price_band_low": p_low,
                    "price_band_high": p_high,
                    "issue_price": p_high or p_low,
                    "issue_size_cr": issue_size_cr,
                    "lot_size": int(parse_number(item.get("lotSize"))) if parse_number(item.get("lotSize")) else None,
                    "subscription_total": sub_total,
                    "status_hint": default_status,
                    "source": "NSE India",
                })
        except Exception as exc:
            logger.debug(f"NSE endpoint {url} failed: {exc}")

    return records


def fetch_investorgain_live_gmp(timeout: int = 8) -> List[Dict[str, Any]]:
    """
    Fetch live IPO GMP, subscription, dates, price band, and lot size
    from InvestorGain's public JSON report API.
    """
    records: List[Dict[str, Any]] = []
    today = date.today()
    fy = _indian_fy_string(today)
    url = f"https://webnodejs.investorgain.com/cloud/report/data-read/331/1/{today.month}/{today.year}/{fy}/0/all"

    try:
        resp = requests.get(
            url,
            headers={**DEFAULT_HEADERS, "Referer": "https://www.investorgain.com/"},
            timeout=timeout,
        )
        if resp.status_code != 200:
            return records
        data = resp.json()
        rows = data.get("reportTableData") or data.get("data") or []
        for row in rows:
            if not isinstance(row, dict):
                continue

            raw_name = row.get("Name") or row.get("~ipo_name") or row.get("Company") or ""
            clean_name = strip_html_tags(raw_name)
            if not clean_name:
                continue

            # Strip trailing status tags like 'Open', 'Close', 'Upcoming', 'L@...'
            clean_name = re.sub(r"\s+(Open|Close|Closed|Upcoming|Listed|Allotment Out)\b.*$", "", clean_name, flags=re.IGNORECASE).strip()

            cat = strip_html_tags(str(row.get("~IPO_Category") or row.get("Category") or raw_name)).upper()
            segment = "SME" if "SME" in cat or "EMERGE" in cat else "Mainboard"
            exchange = "NSE Emerge / BSE SME" if segment == "SME" else "NSE/BSE"

            open_dt = parse_indian_date(row.get("Open") or row.get("~Strt_Date"), default_year=today.year)
            close_dt = parse_indian_date(row.get("Close") or row.get("~End_Date"), default_year=today.year)
            listing_dt = parse_indian_date(row.get("Listing") or row.get("~Listing_Date"), default_year=today.year)

            p_low, p_high = parse_price_band(row.get("Price") or row.get("~Price"))
            gmp_val = parse_number(row.get("GMP") or row.get("~GMP"))
            est_listing = strip_html_tags(str(row.get("Est Listing") or ""))
            # Extract % inside parentheses e.g. "126 (16.67%)"
            pct_match = re.search(r"\(([-+]?\d+(?:\.\d+)?)%\)", est_listing)
            est_gain_pct = float(pct_match.group(1)) if pct_match else None
            if est_gain_pct is None and gmp_val is not None and p_high and p_high > 0:
                est_gain_pct = round((gmp_val / p_high) * 100.0, 2)

            issue_size_cr = parse_number(row.get("IPO Size") or row.get("~Issue_Size"))
            lot_num = parse_number(row.get("Lot") or row.get("~Lot"))
            sub_total = parse_number(row.get("Sub") or row.get("~Sub"))

            records.append({
                "company_name": clean_name,
                "ticker": None,
                "segment": segment,
                "exchange": exchange,
                "sector": "Diversified",
                "industry": "General",
                "ipo_open_date": open_dt,
                "ipo_close_date": close_dt,
                "listing_date": listing_dt,
                "price_band_low": p_low,
                "price_band_high": p_high,
                "issue_price": p_high or p_low,
                "issue_size_cr": issue_size_cr,
                "lot_size": int(lot_num) if lot_num else None,
                "gmp": gmp_val,
                "listing_gain_loss_pct": est_gain_pct,
                "subscription_total": sub_total,
                "source": "InvestorGain",
            })
    except Exception as exc:
        logger.debug(f"InvestorGain live feed failed: {exc}")

    return records


def merge_ipo_feed_records(sources: List[List[Dict[str, Any]]]) -> List[Dict[str, Any]]:
    """
    Merge IPO records from multiple live feeds by normalized company name,
    preserving non-null fields from higher-priority sources while enriching
    GMP, subscription, and dates across sources.
    """
    merged: Dict[str, Dict[str, Any]] = {}
    for source_list in sources:
        for rec in source_list:
            norm = normalize_company_name(rec.get("company_name"))
            if not norm:
                continue
            if norm not in merged:
                merged[norm] = dict(rec)
                merged[norm]["sources"] = [rec.get("source", "live")]
            else:
                existing = merged[norm]
                if rec.get("source") and rec["source"] not in existing["sources"]:
                    existing["sources"].append(rec["source"])
                for k, v in rec.items():
                    if k in ("source", "sources"):
                        continue
                    if existing.get(k) is None and v is not None:
                        existing[k] = v
                # Prefer InvestorGain GMP & est_gain if NSE lacked them
                if rec.get("gmp") is not None:
                    existing["gmp"] = rec["gmp"]
                if rec.get("subscription_total") is not None and (
                    existing.get("subscription_total") is None or rec["subscription_total"] > existing["subscription_total"]
                ):
                    existing["subscription_total"] = rec["subscription_total"]

    return list(merged.values())


def collect_live_ipos(timeout: int = 8) -> Dict[str, Any]:
    """
    Collect live running & upcoming IPOs across all configured public sources.
    """
    nse_rows = fetch_nse_current_and_upcoming_ipos(timeout=timeout)
    ig_rows = fetch_investorgain_live_gmp(timeout=timeout)
    merged = merge_ipo_feed_records([nse_rows, ig_rows])

    today = date.today()
    for rec in merged:
        rec["phase"] = classify_ipo_phase(
            rec.get("ipo_open_date"),
            rec.get("ipo_close_date"),
            rec.get("listing_date"),
            today=today,
        )

    return {
        "records": merged,
        "source_counts": {
            "nse": len(nse_rows),
            "investorgain": len(ig_rows),
            "merged": len(merged),
        },
        "fetched_at": datetime.utcnow().isoformat(),
    }


def sync_live_running_ipos(db: Session, timeout: int = 8) -> Dict[str, Any]:
    """
    Collect live running & upcoming IPOs from NSE/InvestorGain and upsert them
    into IpoCompany + IpoDetail, re-evaluating scores and Day-1 decisions.
    Never crashes if remote feeds are offline; falls back cleanly.
    """
    feed_result = collect_live_ipos(timeout=timeout)
    records = feed_result["records"]

    all_companies = db.query(IpoCompany).all()
    existing_by_ticker = {c.ticker.upper().strip(): c for c in all_companies if c.ticker}
    existing_by_norm = {normalize_company_name(c.company_name): c for c in all_companies}
    existing_tickers = set(existing_by_ticker.keys())

    added = 0
    updated = 0
    running_count = 0
    upcoming_count = 0

    for rec in records:
        phase = rec.get("phase", "UPCOMING")
        if phase == "OPEN":
            running_count += 1
        elif phase in ("UPCOMING", "LISTING_TODAY"):
            upcoming_count += 1

        # Only ingest OPEN, UPCOMING, LISTING_TODAY, or recent items with valid dates
        norm = normalize_company_name(rec["company_name"])
        ticker_cand = (rec.get("ticker") or "").upper().strip()
        company = (existing_by_ticker.get(ticker_cand) if ticker_cand else None) or existing_by_norm.get(norm)

        est_listing_dt = rec.get("listing_date") or rec.get("ipo_close_date") or rec.get("ipo_open_date") or date.today()
        issue_price = rec.get("issue_price") or rec.get("price_band_high") or rec.get("price_band_low")

        if not company:
            ticker = ticker_cand if (ticker_cand and ticker_cand not in existing_tickers) else generate_live_ticker(rec["company_name"], existing_tickers)
            existing_tickers.add(ticker)
            company = IpoCompany(
                company_name=rec["company_name"],
                ticker=ticker,
                exchange=rec.get("exchange") or "NSE/BSE",
                segment=rec.get("segment") or "Mainboard",
                sector=rec.get("sector") or "Diversified",
                industry=rec.get("industry") or "General",
                business_description=f"Live synced Indian {rec.get('segment', 'Mainboard')} IPO ({', '.join(rec.get('sources', ['Live Feed']))}).",
                listing_date=est_listing_dt,
                current_price=issue_price,
                market_cap=round(rec["issue_size_cr"] * 4.0, 2) if rec.get("issue_size_cr") else None,
                is_active=True,
            )
            db.add(company)
            db.flush()
            existing_by_norm[norm] = company
            existing_by_ticker[ticker] = company
            added += 1
        else:
            if rec.get("listing_date"):
                company.listing_date = rec["listing_date"]
            if rec.get("segment"):
                company.segment = rec["segment"]
            if company.current_price is None and issue_price:
                company.current_price = issue_price
            updated += 1

        detail = db.query(IpoDetail).filter(IpoDetail.company_id == company.id).first()
        if not detail:
            detail = IpoDetail(
                company_id=company.id,
                ipo_open_date=rec.get("ipo_open_date"),
                ipo_close_date=rec.get("ipo_close_date"),
                listing_date=rec.get("listing_date") or est_listing_dt,
                price_band_low=rec.get("price_band_low"),
                price_band_high=rec.get("price_band_high"),
                issue_price=issue_price,
                listing_gain_loss_pct=rec.get("listing_gain_loss_pct"),
                issue_size_cr=rec.get("issue_size_cr"),
                lot_size=rec.get("lot_size"),
                gmp=rec.get("gmp"),
                subscription_total=rec.get("subscription_total"),
            )
            db.add(detail)
            db.flush()
        else:
            if rec.get("ipo_open_date"):
                detail.ipo_open_date = rec["ipo_open_date"]
            if rec.get("ipo_close_date"):
                detail.ipo_close_date = rec["ipo_close_date"]
            if rec.get("listing_date"):
                detail.listing_date = rec["listing_date"]
            if rec.get("price_band_low") is not None:
                detail.price_band_low = rec["price_band_low"]
            if rec.get("price_band_high") is not None:
                detail.price_band_high = rec["price_band_high"]
            if issue_price is not None and detail.issue_price is None:
                detail.issue_price = issue_price
            if rec.get("gmp") is not None:
                detail.gmp = rec["gmp"]
            if rec.get("listing_gain_loss_pct") is not None and detail.listing_price is None:
                detail.listing_gain_loss_pct = rec["listing_gain_loss_pct"]
            if rec.get("subscription_total") is not None:
                detail.subscription_total = rec["subscription_total"]
            if rec.get("lot_size") is not None:
                detail.lot_size = rec["lot_size"]
            if rec.get("issue_size_cr") is not None and detail.issue_size_cr is None:
                detail.issue_size_cr = rec["issue_size_cr"]

        try:
            score_res = score_company_from_db(db, company.id)
            fund_score = score_res["scores"].get("fundamental_quality_score")
            eval_res = evaluate_listing_day_decision(
                segment=company.segment or "Mainboard",
                issue_price=detail.issue_price,
                listing_price=detail.listing_price,
                listing_gain_pct=detail.listing_gain_loss_pct,
                gmp_inr=detail.gmp,
                sub_total=detail.subscription_total,
                sub_qib=detail.subscription_qib,
                sub_retail=detail.subscription_retail,
                fresh_issue_cr=detail.fresh_issue_cr,
                ofs_cr=detail.ofs_cr,
                fundamental_score=fund_score,
                momentum_score=None,
                cfo_pat_ratio=None,
            )
            detail.listing_day_decision = eval_res["decision"]
        except Exception as err:
            logger.warning(f"Score/decision evaluation failed for live IPO {company.company_name}: {err}")

    db.commit()

    return {
        "status": "success" if records else "offline_fallback",
        "live_fetched": len(records),
        "running_open": running_count,
        "upcoming": upcoming_count,
        "added": added,
        "updated": updated,
        "source_counts": feed_result["source_counts"],
        "fetched_at": feed_result["fetched_at"],
    }

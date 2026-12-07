# ──────────────────────────────────────────────────────────────────────
# Unified Primary & Secondary Market IPO Buy-Percentage Engine
# Combines:
#   1. Fundamental Quality & Governance (Engine A)
#   2. Live Secondary Market Pricing & Valuation Margin of Safety
#   3. Demand / Technicals / Momentum (yfinance + TA Engine + Subscription)
#   4. News & Social Media Sentiment (Google News + Reddit/Stocktwits)
# Outputs an explicit 0–100% Buy Conviction % for both IPO & Secondary Market
# ──────────────────────────────────────────────────────────────────────

import logging
from datetime import datetime
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from models_ipo import IpoCompany, IpoMarketAnalysis, IpoScore, IncomeStatement
from services.ipo_sentiment_service import analyze_and_store_ipo_sentiment
from services.live_ipo_collector import classify_ipo_phase
from services.scoring_service import score_company_from_db
from services.stock_service import get_stock_info
from services.ta_service import get_stock_ta_data

logger = logging.getLogger(__name__)


def _clamp(val: float, low: float = 0.0, high: float = 100.0) -> float:
    return round(max(low, min(high, val)), 1)


def _classify_primary_action(pct: float, is_override: bool) -> str:
    if is_override:
        return "AVOID"
    if pct >= 78.0:
        return "STRONG APPLY"
    if pct >= 64.0:
        return "APPLY"
    if pct >= 50.0:
        return "SELECTIVE / LISTING GAIN"
    if pct >= 36.0:
        return "NEUTRAL / WATCH"
    return "AVOID"


def _classify_secondary_action(
    pct: float,
    fundamental_score: float,
    return_vs_issue_pct: Optional[float],
    rsi_14: Optional[float],
    is_override: bool,
) -> str:
    if is_override:
        return "AVOID"
    overbought = (rsi_14 is not None and rsi_14 >= 74.0) or (
        return_vs_issue_pct is not None and return_vs_issue_pct >= 65.0
    )
    if pct >= 78.0 and not overbought:
        return "STRONG BUY"
    if pct >= 64.0:
        return "WAIT FOR DIP" if (overbought and pct < 75.0) else "ACCUMULATE"
    if pct >= 50.0:
        if overbought:
            return "WAIT FOR DIP"
        return "HOLD / WATCH"
    if fundamental_score >= 65.0 and pct >= 38.0:
        return "WAIT FOR DIP"
    return "AVOID"


def _compute_suggested_allocation(buy_pct: float, action: str, segment: str) -> float:
    if action in ("AVOID", "WAIT FOR DIP", "NEUTRAL / WATCH") or buy_pct < 50.0:
        return 0.0
    is_sme = (segment or "").upper() == "SME"
    # Scale linearly from 50% -> 100%
    norm = (buy_pct - 50.0) / 50.0
    if is_sme:
        return round(1.0 + norm * 2.0, 1)  # 1.0% - 3.0% for SME liquidity safety
    return round(1.5 + norm * 4.5, 1)      # 1.5% - 6.0% for Mainboard


def compute_buy_analysis(
    company_name: str,
    ticker: str,
    segment: str,
    ipo_phase: str,
    issue_price: Optional[float] = None,
    listing_price: Optional[float] = None,
    db_current_price: Optional[float] = None,
    market_cap: Optional[float] = None,
    gmp_inr: Optional[float] = None,
    sub_total: Optional[float] = None,
    sub_qib: Optional[float] = None,
    fresh_issue_cr: Optional[float] = None,
    ofs_cr: Optional[float] = None,
    latest_eps: Optional[float] = None,
    latest_pat: Optional[float] = None,
    peer_median_pe: Optional[float] = None,
    scores: Optional[Dict[str, Any]] = None,
    live_quote: Optional[Dict[str, Any]] = None,
    ta_data: Optional[Dict[str, Any]] = None,
    sentiment: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    Pure deterministic calculator producing Primary & Secondary Market Buy %
    alongside component breakdowns and actionable strategy commentary.
    """
    sc = scores or {}
    reasons_for: List[str] = []
    reasons_against: List[str] = []

    # 1. Live Price & Post-Listing Returns
    live_price = None
    price_change_pct = None
    if live_quote and (live_quote.get("current_price") or 0) > 0:
        live_price = float(live_quote["current_price"])
        price_change_pct = live_quote.get("change_percent")
    else:
        live_price = db_current_price or listing_price or issue_price

    return_vs_issue_pct = (
        round(((live_price - issue_price) / issue_price) * 100.0, 2)
        if (live_price and issue_price and issue_price > 0)
        else None
    )
    return_vs_listing_pct = (
        round(((live_price - listing_price) / listing_price) * 100.0, 2)
        if (live_price and listing_price and listing_price > 0)
        else None
    )

    # Live P/E at current price
    live_pe = None
    if live_price and latest_eps and latest_eps > 0:
        live_pe = round(live_price / latest_eps, 2)
    elif market_cap and latest_pat and latest_pat > 0 and issue_price and live_price:
        adjusted_mcap = market_cap * (live_price / issue_price)
        live_pe = round(adjusted_mcap / latest_pat, 2)

    # 2. Fundamental Component (0-100)
    fund_q = sc.get("fundamental_quality_score")
    biz_q = sc.get("business_quality_score")
    gov_q = sc.get("governance_score")
    final_q = sc.get("final_research_score")
    risk_score = float(sc.get("risk_score") if sc.get("risk_score") is not None else 35.0)
    confidence_score = float(sc.get("confidence_score") if sc.get("confidence_score") is not None else 55.0)
    is_override = bool(sc.get("is_critical_override", False))

    if fund_q is not None:
        fundamental_component = _clamp(
            fund_q * 0.60
            + (biz_q if biz_q is not None else fund_q) * 0.20
            + (gov_q if gov_q is not None else fund_q) * 0.20
        )
    elif final_q is not None:
        fundamental_component = _clamp(float(final_q))
    else:
        fundamental_component = 50.0

    if fundamental_component >= 72.0:
        reasons_for.append(f"Strong fundamental & governance quality ({fundamental_component:.0f}/100)")
    elif fundamental_component < 45.0:
        reasons_against.append(f"Weak fundamental quality score ({fundamental_component:.0f}/100)")

    # 3. Valuation Component (Primary vs Secondary Live)
    base_val = float(sc.get("valuation_score") if sc.get("valuation_score") is not None else 52.0)
    ipo_qual = float(sc.get("ipo_quality_score") if sc.get("ipo_quality_score") is not None else 55.0)
    primary_val_struct = _clamp(base_val * 0.55 + ipo_qual * 0.45)

    sec_val = base_val
    if live_pe is not None and peer_median_pe and peer_median_pe > 0:
        pe_prem_pct = ((live_pe - peer_median_pe) / peer_median_pe) * 100.0
        if pe_prem_pct <= -15.0:
            sec_val += 14.0
            reasons_for.append(f"Attractive secondary valuation: live P/E ({live_pe}x) is {abs(pe_prem_pct):.0f}% below peers")
        elif pe_prem_pct <= 5.0:
            sec_val += 6.0
        elif pe_prem_pct >= 50.0:
            sec_val -= 20.0
            reasons_against.append(f"Stretched secondary valuation: live P/E ({live_pe}x) is {pe_prem_pct:.0f}% above peers")
        elif pe_prem_pct >= 25.0:
            sec_val -= 10.0

    if return_vs_issue_pct is not None:
        if return_vs_issue_pct >= 75.0:
            sec_val -= 14.0
            reasons_against.append(f"Trading +{return_vs_issue_pct:.1f}% above issue price (elevated valuation stretch)")
        elif return_vs_issue_pct <= -12.0 and fundamental_component >= 65.0:
            sec_val += 10.0
            reasons_for.append(f"Pullback opportunity: quality business trading {return_vs_issue_pct:.1f}% below issue price")

    if return_vs_listing_pct is not None and -30.0 <= return_vs_listing_pct <= -10.0 and fundamental_component >= 65.0:
        sec_val += 6.0
        reasons_for.append(f"Healthy post-listing cooling ({return_vs_listing_pct:.1f}% off listing price)")

    valuation_component = _clamp(sec_val)

    # 4. Momentum / Demand / Technicals Component
    gmp_pct = ((gmp_inr / issue_price) * 100.0) if (gmp_inr is not None and issue_price and issue_price > 0) else None
    total_issue = (fresh_issue_cr or 0.0) + (ofs_cr or 0.0)
    ofs_pct = (ofs_cr / total_issue * 100.0) if total_issue > 0 else None

    demand_score = 48.0
    if sub_qib is not None:
        if sub_qib >= 30.0:
            demand_score += 20.0
            reasons_for.append(f"Strong QIB institutional demand ({sub_qib:.1f}x)")
        elif sub_qib >= 10.0:
            demand_score += 12.0
        elif sub_qib < 2.0:
            demand_score -= 14.0
            reasons_against.append(f"Muted QIB institutional participation ({sub_qib:.1f}x)")
    if sub_total is not None:
        if sub_total >= 35.0:
            demand_score += 14.0
        elif sub_total >= 10.0:
            demand_score += 7.0
        elif sub_total < 2.0:
            demand_score -= 10.0
    if gmp_pct is not None:
        if gmp_pct >= 30.0:
            demand_score += 14.0
            reasons_for.append(f"Strong grey-market demand (GMP +{gmp_pct:.1f}%)")
        elif gmp_pct >= 10.0:
            demand_score += 7.0
        elif gmp_pct < 0:
            demand_score -= 14.0
            reasons_against.append(f"Negative GMP ({gmp_pct:.1f}%) indicates weak listing sentiment")
    if ofs_pct is not None and ofs_pct >= 80.0:
        demand_score -= 10.0
        reasons_against.append(f"Heavy OFS supply overhang ({ofs_pct:.0f}% promoter/investor exit)")
    demand_score = _clamp(demand_score)

    technical_score = None
    technical_stance = None
    rsi_14 = None
    if ta_data and (ta_data.get("setup_score") or 0) > 0 and not ta_data.get("error"):
        technical_score = float(ta_data["setup_score"])
        technical_stance = ta_data.get("overall_stance")
        rsi_14 = ta_data.get("rsi_14")

    if ipo_phase in ("OPEN", "UPCOMING", "LISTING_TODAY"):
        momentum_component = demand_score
    else:
        if technical_score is not None:
            tech_adj = technical_score
            if rsi_14 is not None:
                if rsi_14 >= 78.0:
                    tech_adj -= 10.0
                    reasons_against.append(f"Overbought secondary RSI ({rsi_14:.1f})")
                elif 42.0 <= rsi_14 <= 64.0:
                    tech_adj += 5.0
                    reasons_for.append(f"Constructive secondary RSI zone ({rsi_14:.1f})")
            momentum_component = _clamp(tech_adj * 0.75 + demand_score * 0.25)
            if technical_score >= 65.0:
                reasons_for.append(f"Bullish secondary technical setup ({technical_score:.0f}/100, {technical_stance})")
            elif technical_score < 40.0:
                reasons_against.append(f"Weak secondary price structure ({technical_score:.0f}/100, {technical_stance})")
        else:
            momentum_component = demand_score

    # 5. News & Social Media Sentiment Component
    sent = sentiment or {}
    sentiment_component = _clamp(float(sent.get("overall_sentiment_score") if sent.get("overall_sentiment_score") is not None else 50.0))
    if sentiment_component >= 66.0:
        reasons_for.append(
            f"Positive news & social buzz ({sentiment_component:.0f}/100 across {sent.get('news_count', 0)} news, {sent.get('social_count', 0)} social)"
        )
    elif sentiment_component <= 36.0:
        reasons_against.append(f"Bearish news & social sentiment ({sentiment_component:.0f}/100)")

    # 6. Compute Primary & Secondary Buy Percentages
    raw_primary = (
        fundamental_component * 0.35
        + primary_val_struct * 0.25
        + demand_score * 0.25
        + sentiment_component * 0.15
    )
    if risk_score > 65.0:
        raw_primary -= (risk_score - 65.0) * 0.40
    if is_override:
        raw_primary = min(raw_primary, 25.0)
    primary_buy_pct = _clamp(raw_primary)

    raw_secondary = (
        fundamental_component * 0.40
        + valuation_component * 0.25
        + momentum_component * 0.20
        + sentiment_component * 0.15
    )
    if risk_score > 65.0:
        raw_secondary -= (risk_score - 65.0) * 0.45
    if confidence_score < 40.0:
        raw_secondary = min(raw_secondary, 52.0)
        reasons_against.append(f"Lower data confidence ({confidence_score:.0f}/100): position size capped")
    if is_override:
        raw_secondary = min(raw_secondary, 25.0)
        reasons_against.insert(0, "Critical risk override active")
    secondary_buy_pct = _clamp(raw_secondary)

    is_pre_listing = ipo_phase in ("OPEN", "UPCOMING", "LISTING_TODAY")
    hero_pct = primary_buy_pct if is_pre_listing else secondary_buy_pct
    primary_action = _classify_primary_action(primary_buy_pct, is_override)
    secondary_action = _classify_secondary_action(
        secondary_buy_pct, fundamental_component, return_vs_issue_pct, rsi_14, is_override
    )
    hero_action = primary_action if is_pre_listing else secondary_action
    allocation_pct = _compute_suggested_allocation(hero_pct, hero_action, segment)

    if is_pre_listing:
        entry_strategy = (
            f"Primary IPO Verdict: {primary_action} ({primary_buy_pct:.0f}%). "
            f"Post-listing Secondary Market Readiness: {secondary_buy_pct:.0f}% ({secondary_action}). "
            + (
                f"Suggested max allocation: {allocation_pct}% of portfolio."
                if allocation_pct > 0
                else "Avoid aggressive allocation; wait for post-listing price discovery."
            )
        )
    else:
        price_str = f"₹{live_price:,.2f}" if live_price else "current levels"
        entry_strategy = (
            f"Secondary Market Verdict at {price_str}: {secondary_action} ({secondary_buy_pct:.0f}% buy conviction). "
            + (
                f"Suggested max equity allocation: {allocation_pct}%."
                if allocation_pct > 0
                else "Wait for valuation cooling / technical base before entering in secondary market."
            )
        )

    return {
        "ipo_phase": ipo_phase,
        "live_price": live_price,
        "price_change_pct": price_change_pct,
        "return_vs_issue_pct": return_vs_issue_pct,
        "return_vs_listing_pct": return_vs_listing_pct,
        "live_pe": live_pe,
        "technical_score": technical_score,
        "technical_stance": technical_stance,
        "rsi_14": rsi_14,
        "fundamental_component": fundamental_component,
        "valuation_component": valuation_component,
        "momentum_component": momentum_component,
        "sentiment_component": sentiment_component,
        "primary_buy_pct": primary_buy_pct,
        "secondary_buy_pct": secondary_buy_pct,
        "buy_percentage": hero_pct,
        "action_label": hero_action,
        "primary_action": primary_action,
        "secondary_action": secondary_action,
        "suggested_allocation_pct": allocation_pct,
        "entry_strategy": entry_strategy,
        "reasons_for": reasons_for[:6],
        "reasons_against": reasons_against[:6],
        "details": {
            "weights_primary": {"fundamental": 0.35, "valuation_structure": 0.25, "demand_gmp": 0.25, "sentiment": 0.15},
            "weights_secondary": {"fundamental": 0.40, "live_valuation": 0.25, "technicals_momentum": 0.20, "sentiment": 0.15},
            "primary_val_struct": primary_val_struct,
            "demand_score": demand_score,
            "confidence_score": confidence_score,
            "risk_score": risk_score,
        },
    }


def analyze_company_buy_opportunity(
    db: Session,
    company_id: int,
    refresh_live_market: bool = True,
    refresh_sentiment: bool = False,
) -> Dict[str, Any]:
    """
    Full orchestration for one IPO company:
    1. Ensures Engine A fundamental scores are present
    2. Refreshes live secondary price & TA (for listed IPOs when refresh_live_market=True)
    3. Fetches/loads News + Social Media sentiment
    4. Computes & persists IpoMarketAnalysis with Primary & Secondary Buy %
    """
    company = db.query(IpoCompany).filter(IpoCompany.id == company_id).first()
    if not company:
        raise ValueError(f"Company ID {company_id} not found")

    detail = company.ipo_detail
    ipo_phase = classify_ipo_phase(
        detail.ipo_open_date if detail else None,
        detail.ipo_close_date if detail else None,
        detail.listing_date if detail else company.listing_date,
    )

    # Ensure Engine A score exists
    latest_score = company.scores[0] if company.scores else None
    if not latest_score:
        score_company_from_db(db, company.id)
        db.refresh(company)
        latest_score = company.scores[0] if company.scores else None

    scores_dict: Dict[str, Any] = {}
    if latest_score:
        scores_dict = {
            "final_research_score": latest_score.final_research_score or latest_score.overall_score,
            "fundamental_quality_score": latest_score.fundamental_quality_score,
            "business_quality_score": latest_score.business_quality_score,
            "governance_score": latest_score.governance_score,
            "valuation_score": latest_score.valuation_score,
            "ipo_quality_score": latest_score.ipo_quality_score,
            "risk_score": latest_score.risk_score,
            "confidence_score": latest_score.confidence_score,
            "is_critical_override": latest_score.is_critical_override,
        }

    # Latest EPS/PAT & peer median P/E
    latest_inc = (
        db.query(IncomeStatement)
        .filter(IncomeStatement.company_id == company.id, IncomeStatement.period_type == "annual")
        .order_by(IncomeStatement.period_end_date.desc())
        .first()
    )
    latest_eps = latest_inc.eps if latest_inc else None
    latest_pat = latest_inc.pat if latest_inc else None

    peer_pes = [
        c.current_price / inc.eps
        for c in db.query(IpoCompany).filter(IpoCompany.sector == company.sector, IpoCompany.id != company.id).all()
        for inc in c.income_statements[-1:]
        if c.current_price and inc.eps and inc.eps > 0
    ]
    peer_median_pe = (sorted(peer_pes)[len(peer_pes) // 2]) if peer_pes else None

    # Live secondary market quote & TA for listed stocks
    live_quote = None
    ta_data = None
    if refresh_live_market and ipo_phase == "LISTED" and company.ticker:
        try:
            quote = get_stock_info(company.ticker)
            if (quote.get("current_price") or 0) > 0:
                live_quote = quote
                old_price = company.current_price
                company.current_price = quote["current_price"]
                if company.market_cap and old_price and old_price > 0:
                    company.market_cap = round(company.market_cap * (quote["current_price"] / old_price), 2)
        except Exception as exc:
            logger.debug(f"Live quote fetch skipped for {company.ticker}: {exc}")

        try:
            ta = get_stock_ta_data(company.ticker, period="6M")
            if not ta.get("error") and (ta.get("setup_score") or 0) > 0:
                ta_data = ta
        except Exception as exc:
            logger.debug(f"TA fetch skipped for {company.ticker}: {exc}")

    # News & Social Sentiment
    sentiment = analyze_and_store_ipo_sentiment(db, company.id, force_refresh=refresh_sentiment)

    analysis_res = compute_buy_analysis(
        company_name=company.company_name,
        ticker=company.ticker,
        segment=company.segment or "Mainboard",
        ipo_phase=ipo_phase,
        issue_price=detail.issue_price if detail else None,
        listing_price=detail.listing_price if detail else None,
        db_current_price=company.current_price,
        market_cap=company.market_cap,
        gmp_inr=detail.gmp if detail else None,
        sub_total=detail.subscription_total if detail else None,
        sub_qib=detail.subscription_qib if detail else None,
        fresh_issue_cr=detail.fresh_issue_cr if detail else None,
        ofs_cr=detail.ofs_cr if detail else None,
        latest_eps=latest_eps,
        latest_pat=latest_pat,
        peer_median_pe=peer_median_pe,
        scores=scores_dict,
        live_quote=live_quote,
        ta_data=ta_data,
        sentiment=sentiment,
    )

    # Persist / Upsert IpoMarketAnalysis
    existing = db.query(IpoMarketAnalysis).filter(IpoMarketAnalysis.company_id == company.id).first()
    if not existing:
        existing = IpoMarketAnalysis(company_id=company.id)
        db.add(existing)

    existing.analyzed_at = datetime.utcnow()
    existing.ipo_phase = analysis_res["ipo_phase"]
    existing.live_price = analysis_res["live_price"]
    existing.price_change_pct = analysis_res["price_change_pct"]
    existing.return_vs_issue_pct = analysis_res["return_vs_issue_pct"]
    existing.return_vs_listing_pct = analysis_res["return_vs_listing_pct"]
    existing.live_pe = analysis_res["live_pe"]
    existing.technical_score = analysis_res["technical_score"]
    existing.technical_stance = analysis_res["technical_stance"]
    existing.rsi_14 = analysis_res["rsi_14"]
    existing.fundamental_component = analysis_res["fundamental_component"]
    existing.valuation_component = analysis_res["valuation_component"]
    existing.momentum_component = analysis_res["momentum_component"]
    existing.sentiment_component = analysis_res["sentiment_component"]
    existing.primary_buy_pct = analysis_res["primary_buy_pct"]
    existing.secondary_buy_pct = analysis_res["secondary_buy_pct"]
    existing.buy_percentage = analysis_res["buy_percentage"]
    existing.action_label = analysis_res["action_label"]
    existing.secondary_action = analysis_res["secondary_action"]
    existing.suggested_allocation_pct = analysis_res["suggested_allocation_pct"]
    existing.entry_strategy = analysis_res["entry_strategy"]
    existing.reasons_for = analysis_res["reasons_for"]
    existing.reasons_against = analysis_res["reasons_against"]
    existing.details = analysis_res["details"]
    company.buy_analysis_cached_at = existing.analyzed_at

    db.commit()
    db.refresh(existing)

    return {
        "company_id": company.id,
        "company_name": company.company_name,
        "ticker": company.ticker,
        "sentiment": sentiment,
        "analysis": analysis_res,
    }


def batch_analyze_active_and_recent(
    db: Session,
    limit: int = 20,
    refresh_live_market: bool = True,
    refresh_sentiment: bool = False,
) -> Dict[str, Any]:
    """
    Analyze running/upcoming and most recently listed IPOs in batch so the
    dashboard displays Buy % and Sentiment across the active slate.
    """
    companies = db.query(IpoCompany).order_by(IpoCompany.listing_date.desc()).limit(limit).all()
    processed = 0
    errors = 0
    for c in companies:
        try:
            analyze_company_buy_opportunity(
                db,
                c.id,
                refresh_live_market=refresh_live_market,
                refresh_sentiment=refresh_sentiment,
            )
            processed += 1
        except Exception as exc:
            logger.warning(f"Batch analysis error for {c.company_name}: {exc}")
            errors += 1

    return {"processed": processed, "errors": errors, "total_attempted": len(companies)}

"""IPO read models: list, detail, financials, stats. Write paths live in ingest.py and services/*."""
from typing import Any, Dict, List, Optional

from sqlalchemy import extract, or_
from sqlalchemy.orm import Session, joinedload

from app.core.cache import Cache
from app.core.errors import AppError
from models_ipo import (BalanceSheet, CashFlowStatement, IncomeStatement, IpoCompany, IpoScore,
                        ScoreHistory)
from services.financial_engine import cagr, calculate_all_ratios, growth_consistency
from services.ipo_buy_engine import compute_buy_analysis
from services.live_ipo_collector import classify_ipo_phase

# The list endpoint is the heaviest read: cache it briefly and drop it whenever data changes.
list_cache = Cache(maxsize=64, ttl=120)
SORTABLE = {"listing_date", "company_name", "ticker", "sector", "market_cap", "current_price"}


def invalidate() -> None:
    list_cache.clear()


def _iso(value) -> Optional[str]:
    return str(value) if value is not None else None


def score_dict(s: IpoScore, full: bool = False) -> Dict[str, Any]:
    out = {
        "final_research_score": s.final_research_score or s.overall_score,
        "overall": s.final_research_score or s.overall_score,
        "status": s.research_status,
        "fundamental_quality": s.fundamental_quality_score,
        "business_quality": s.business_quality_score,
        "governance": s.governance_score,
        "valuation": s.valuation_score,
        "ipo_quality": s.ipo_quality_score,
        "risk": s.risk_score,
        "confidence": s.confidence_score,
        "investment_setup": s.investment_setup_score,
        "growth": s.growth_score,
        "profitability": s.profitability_score,
        "cash_flow": s.cash_flow_score,
        "balance_sheet": s.balance_sheet_score,
        "moat": s.moat_score,
        "stability": s.stability_score,
        "is_critical_override": s.is_critical_override,
        "override_reason": s.override_reason,
        "positive_factors": s.positive_factors or [],
        "negative_factors": s.negative_factors or [],
        "warnings": s.warnings or [],
    }
    if full:
        out.update({"scoring_model_version": s.scoring_model_version or "1.0",
                    "details": s.score_details or {}, "calculated_at": _iso(s.calculated_at)})
    return out


def _scores_for_engine(s: Optional[IpoScore]) -> Dict[str, Any]:
    if not s:
        return {}
    return {
        "final_research_score": s.final_research_score or s.overall_score,
        "fundamental_quality_score": s.fundamental_quality_score,
        "business_quality_score": s.business_quality_score,
        "governance_score": s.governance_score,
        "valuation_score": s.valuation_score,
        "ipo_quality_score": s.ipo_quality_score,
        "risk_score": s.risk_score,
        "confidence_score": s.confidence_score,
        "is_critical_override": s.is_critical_override,
    }


def sentiment_dict(snap) -> Dict[str, Any]:
    return {
        "analyzed_at": _iso(snap.analyzed_at),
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


def market_analysis_dict(ma) -> Dict[str, Any]:
    keys = ("ipo_phase", "live_price", "price_change_pct", "return_vs_issue_pct", "return_vs_listing_pct",
            "live_pe", "technical_score", "technical_stance", "rsi_14", "fundamental_component",
            "valuation_component", "momentum_component", "sentiment_component", "primary_buy_pct",
            "secondary_buy_pct", "buy_percentage", "action_label", "secondary_action",
            "suggested_allocation_pct", "entry_strategy")
    out = {k: getattr(ma, k) for k in keys}
    out.update({"analyzed_at": _iso(ma.analyzed_at), "reasons_for": ma.reasons_for or [],
                "reasons_against": ma.reasons_against or [], "is_live_refreshed": True})
    return out


def _ipo_summary(d) -> Dict[str, Any]:
    return {
        "issue_open_date": _iso(d.ipo_open_date), "issue_close_date": _iso(d.ipo_close_date),
        "price_band_low": d.price_band_low, "price_band_high": d.price_band_high,
        "issue_price": d.issue_price, "listing_price": d.listing_price,
        "listing_gain_loss_pct": d.listing_gain_loss_pct, "issue_size_cr": d.issue_size_cr,
        "fresh_issue_cr": d.fresh_issue_cr, "ofs_cr": d.ofs_cr, "lot_size": d.lot_size, "gmp": d.gmp,
        "listing_day_decision": d.listing_day_decision,
        "subscription_total": d.subscription_total, "subscription_qib": d.subscription_qib,
        "subscription_nii": d.subscription_nii, "subscription_retail": d.subscription_retail,
    }


def company_phase(c: IpoCompany) -> str:
    d = c.ipo_detail
    return classify_ipo_phase(d.ipo_open_date if d else None, d.ipo_close_date if d else None,
                              d.listing_date if d else c.listing_date)


def company_summary(c: IpoCompany, ipo_phase: str) -> Dict[str, Any]:
    d = c.ipo_detail
    seg = c.segment or "Mainboard"
    latest_score = c.scores[0] if c.scores else None
    data: Dict[str, Any] = {
        "id": c.id, "company_name": c.company_name, "ticker": c.ticker, "exchange": c.exchange,
        "segment": seg, "sector": c.sector, "industry": c.industry,
        "listing_date": _iso(c.listing_date),
        "calendar_year": c.listing_date.year if c.listing_date else None,
        "current_price": c.current_price, "market_cap": c.market_cap, "is_active": c.is_active,
        "source": c.source, "ipo_phase": ipo_phase, "is_running": ipo_phase == "OPEN",
        "is_upcoming": ipo_phase in ("OPEN", "UPCOMING", "LISTING_TODAY"),
    }
    if d:
        data["ipo_summary"] = _ipo_summary(d)
    if latest_score:
        data["score"] = score_dict(latest_score)
    if c.sentiment_snapshots:
        data["sentiment"] = sentiment_dict(c.sentiment_snapshots[0])
    if c.market_analysis:
        data["buy_analysis"] = market_analysis_dict(c.market_analysis)
    else:
        # Deterministic baseline from stored data only (no network); the list cache keeps it cheap.
        baseline = compute_buy_analysis(
            company_name=c.company_name, ticker=c.ticker, segment=seg, ipo_phase=ipo_phase,
            issue_price=d.issue_price if d else None, listing_price=d.listing_price if d else None,
            db_current_price=c.current_price, market_cap=c.market_cap,
            gmp_inr=d.gmp if d else None, sub_total=d.subscription_total if d else None,
            sub_qib=d.subscription_qib if d else None, fresh_issue_cr=d.fresh_issue_cr if d else None,
            ofs_cr=d.ofs_cr if d else None, scores=_scores_for_engine(latest_score),
            sentiment=data.get("sentiment"),
        )
        baseline["is_live_refreshed"] = False
        data["buy_analysis"] = baseline
    return data


def list_companies(db: Session, *, search=None, segment=None, phase=None, year=None, sector=None,
                   industry=None, min_score=None, sort_by="listing_date", order="desc") -> Dict[str, Any]:
    key = (search, segment, phase, year, sector, industry, min_score, sort_by, order)
    cached = list_cache.get(key)
    if cached is not None:
        return cached

    query = db.query(IpoCompany).options(
        joinedload(IpoCompany.ipo_detail), joinedload(IpoCompany.scores),
        joinedload(IpoCompany.market_analysis), joinedload(IpoCompany.sentiment_snapshots),
    ).filter(IpoCompany.is_sample.is_(False))
    if segment and segment.strip().lower() != "all":
        query = query.filter(IpoCompany.segment.ilike(segment.strip()))
    if search and search.strip():
        term = f"%{search.strip()}%"
        query = query.filter(or_(IpoCompany.company_name.ilike(term), IpoCompany.ticker.ilike(term),
                                 IpoCompany.sector.ilike(term), IpoCompany.industry.ilike(term)))
    if year:
        query = query.filter(extract("year", IpoCompany.listing_date) == year)
    if sector:
        query = query.filter(IpoCompany.sector == sector)
    if industry:
        query = query.filter(IpoCompany.industry == industry)
    sort_col = getattr(IpoCompany, sort_by if sort_by in SORTABLE else "listing_date")
    query = query.order_by(sort_col.asc() if order == "asc" else sort_col.desc())

    counts = {"mainboard": 0, "sme": 0, "running": 0, "upcoming": 0, "listed": 0}
    result: List[Dict[str, Any]] = []
    want_phase = phase.strip().upper() if phase and phase.strip().lower() != "all" else None
    for c in query.all():
        latest = c.scores[0] if c.scores else None
        if min_score and (not latest or (latest.overall_score or 0) < min_score):
            continue
        ipo_phase = company_phase(c)
        if want_phase and ipo_phase.upper() != want_phase:
            continue
        counts["sme" if (c.segment or "").upper() == "SME" else "mainboard"] += 1
        if ipo_phase == "OPEN":
            counts["running"] += 1
        elif ipo_phase in ("UPCOMING", "LISTING_TODAY"):
            counts["upcoming"] += 1
        else:
            counts["listed"] += 1
        result.append(company_summary(c, ipo_phase))

    payload = {"companies": result, "total": len(result), "counts": {"total": len(result), **counts}}
    list_cache.set(key, payload)
    return payload


def get_company(db: Session, company_id: int) -> IpoCompany:
    company = db.query(IpoCompany).options(
        joinedload(IpoCompany.ipo_detail), joinedload(IpoCompany.shareholdings),
        joinedload(IpoCompany.scores), joinedload(IpoCompany.market_analysis),
        joinedload(IpoCompany.sentiment_snapshots),
    ).filter(IpoCompany.id == company_id).first()
    if not company:
        raise AppError("Company not found", 404, "not_found")
    return company


def company_detail(db: Session, company_id: int) -> Dict[str, Any]:
    c = get_company(db, company_id)
    phase = company_phase(c)
    result = {
        "id": c.id, "company_name": c.company_name, "ticker": c.ticker, "isin": c.isin,
        "exchange": c.exchange, "segment": c.segment or "Mainboard", "sector": c.sector,
        "industry": c.industry, "business_description": c.business_description,
        "listing_date": _iso(c.listing_date), "face_value": c.face_value,
        "current_price": c.current_price, "market_cap": c.market_cap, "is_active": c.is_active,
        "source": c.source, "ipo_phase": phase,
    }
    if c.ipo_detail:
        d = c.ipo_detail
        result["ipo_detail"] = {
            "ipo_open_date": _iso(d.ipo_open_date), "ipo_close_date": _iso(d.ipo_close_date),
            "price_band_low": d.price_band_low, "price_band_high": d.price_band_high,
            "issue_price": d.issue_price, "listing_price": d.listing_price,
            "listing_gain_loss_pct": d.listing_gain_loss_pct, "issue_size_cr": d.issue_size_cr,
            "fresh_issue_cr": d.fresh_issue_cr, "ofs_cr": d.ofs_cr, "lot_size": d.lot_size, "gmp": d.gmp,
            "promoter_holding_pre_ipo": d.promoter_holding_pre_ipo,
            "promoter_holding_post_ipo": d.promoter_holding_post_ipo,
            "subscription_total": d.subscription_total, "subscription_retail": d.subscription_retail,
            "subscription_nii": d.subscription_nii, "subscription_qib": d.subscription_qib,
            "use_of_proceeds": d.use_of_proceeds, "listing_day_decision": d.listing_day_decision,
        }
    result["shareholdings"] = [
        {"as_of_date": _iso(sh.as_of_date), "promoter": sh.promoter_holding, "public": sh.public_holding,
         "institutional": sh.institutional_holding, "fii": sh.fii_holding, "dii": sh.dii_holding,
         "pledge": sh.promoter_pledge}
        for sh in c.shareholdings
    ]
    if c.scores:
        result["score"] = score_dict(c.scores[0], full=True)
    summary = company_summary(c, phase)
    result["buy_analysis"] = summary["buy_analysis"]
    if "sentiment" in summary:
        result["sentiment"] = summary["sentiment"]
    return result


def financials(db: Session, company_id: int, period_type: str = "annual") -> Dict[str, Any]:
    company = db.query(IpoCompany).filter(IpoCompany.id == company_id).first()
    if not company:
        raise AppError("Company not found", 404, "not_found")

    def rows(model):
        return (db.query(model).filter(model.company_id == company_id, model.period_type == period_type)
                .order_by(model.period_end_date.asc()).all())

    incomes = rows(IncomeStatement)
    balances = {str(b.period_end_date): b for b in rows(BalanceSheet)}
    cashflows = {str(c.period_end_date): c for c in rows(CashFlowStatement)}

    periods = []
    for i, inc in enumerate(incomes):
        key = str(inc.period_end_date)
        bal, cf = balances.get(key), cashflows.get(key)
        inc_dict = {k: getattr(inc, k) for k in (
            "revenue", "cost_of_revenue", "gross_profit", "ebitda", "depreciation", "ebit", "finance_cost",
            "other_income", "pbt", "tax", "pat", "eps", "shares_outstanding")}
        bal_dict = {k: getattr(bal, k) for k in (
            "total_assets", "current_assets", "cash_and_equivalents", "receivables", "inventory",
            "total_liabilities", "current_liabilities", "total_debt", "equity")} if bal else {}
        cf_dict = {k: getattr(cf, k) for k in ("cfo", "cfi", "cff", "capex", "fcf")} if cf else {}
        prev = None
        if i > 0:
            p = incomes[i - 1]
            prev = {"revenue": p.revenue, "ebitda": p.ebitda, "pat": p.pat, "eps": p.eps}
        ratios = calculate_all_ratios(income=inc_dict, balance=bal_dict, cashflow=cf_dict, prev_income=prev,
                                      price=company.current_price, market_cap=company.market_cap)
        periods.append({
            "period_end_date": key, "fiscal_year": inc.fiscal_year, "quarter": inc.quarter,
            "income_statement": inc_dict, "balance_sheet": bal_dict, "cash_flow": cf_dict,
            "ratios": {k: round(v, 2) if v is not None else None for k, v in ratios.items()},
        })

    revenues = [x.revenue for x in incomes if x.revenue is not None]
    pats = [x.pat for x in incomes if x.pat is not None]
    growth = {
        "revenue_cagr_3y": cagr(revenues[0], revenues[-1], len(revenues) - 1) if len(revenues) >= 2 else None,
        "pat_cagr_3y": cagr(pats[0], pats[-1], len(pats) - 1) if len(pats) >= 2 else None,
        "revenue_consistency": growth_consistency(revenues),
        "pat_consistency": growth_consistency(pats),
    }
    return {
        "company_id": company_id, "company_name": company.company_name, "period_type": period_type,
        "periods": periods, "total_periods": len(periods),
        "growth_summary": {k: round(v, 2) if v is not None else None for k, v in growth.items()},
    }


def sectors(db: Session) -> Dict[str, Any]:
    out: Dict[str, List[str]] = {}
    for sector, industry in db.query(IpoCompany.sector, IpoCompany.industry).distinct().all():
        bucket = out.setdefault(sector or "Unknown", [])
        if industry and industry not in bucket:
            bucket.append(industry)
    return {"sectors": out}


def stats(db: Session) -> Dict[str, Any]:
    status_counts: Dict[str, int] = {}
    for (status,) in db.query(IpoScore.research_status).all():
        status_counts[status or "UNSCORED"] = status_counts.get(status or "UNSCORED", 0) + 1
    return {"total_companies": db.query(IpoCompany).filter(IpoCompany.is_sample.is_(False)).count(),
            "status_breakdown": status_counts}


def score_history(db: Session, company_id: int) -> Dict[str, Any]:
    history = (db.query(ScoreHistory).filter(ScoreHistory.company_id == company_id)
               .order_by(ScoreHistory.recorded_at.desc()).all())
    return {"company_id": company_id, "history": [
        {"id": h.id, "recorded_at": _iso(h.recorded_at), "scoring_model_version": h.scoring_model_version,
         "final_score": h.final_score or h.overall_score, "previous_score": h.previous_score,
         "change": h.change, "change_reasons": h.change_reasons}
        for h in history]}

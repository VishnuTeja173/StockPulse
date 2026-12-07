# ──────────────────────────────────────────────────────────────────────
# IPO Research Platform – API Routes
# ──────────────────────────────────────────────────────────────────────

from fastapi import APIRouter, HTTPException, Depends, Query
from sqlalchemy.orm import Session, joinedload
from typing import List, Optional
from database import get_db
from models_ipo import (
    IpoCompany, IpoDetail, IncomeStatement, BalanceSheet,
    CashFlowStatement, Shareholding, IpoScore,
    IpoSentimentSnapshot, IpoMarketAnalysis,
)
from services.financial_engine import calculate_all_ratios, cagr, yoy_growth, growth_consistency
from services.live_ipo_collector import classify_ipo_phase
from services.ipo_buy_engine import compute_buy_analysis

router = APIRouter(prefix="/api/ipo", tags=["IPO Research"])


# ═══════════════════════════════════════════════════════════════════════
#  COMPANY ENDPOINTS
# ═══════════════════════════════════════════════════════════════════════

from sqlalchemy import or_, extract

@router.get("/companies")
def list_companies(
    search: Optional[str] = None,
    segment: Optional[str] = None,
    phase: Optional[str] = None,
    year: Optional[int] = None,
    sector: Optional[str] = None,
    industry: Optional[str] = None,
    min_score: Optional[float] = None,
    sort_by: str = Query("listing_date", description="Field to sort by"),
    order: str = Query("desc", description="asc or desc"),
    db: Session = Depends(get_db),
):
    """List all IPO companies with optional filters, dynamic lifecycle phase, and Buy % analysis."""
    query = db.query(IpoCompany).options(
        joinedload(IpoCompany.ipo_detail),
        joinedload(IpoCompany.scores),
        joinedload(IpoCompany.market_analysis),
        joinedload(IpoCompany.sentiment_snapshots),
    )

    if segment and segment.strip().lower() != "all":
        query = query.filter(IpoCompany.segment.ilike(segment.strip()))

    if search and search.strip():
        term = f"%{search.strip()}%"
        query = query.filter(
            or_(
                IpoCompany.company_name.ilike(term),
                IpoCompany.ticker.ilike(term),
                IpoCompany.sector.ilike(term),
                IpoCompany.industry.ilike(term),
            )
        )

    if year:
        query = query.filter(extract('year', IpoCompany.listing_date) == year)
    if sector:
        query = query.filter(IpoCompany.sector == sector)
    if industry:
        query = query.filter(IpoCompany.industry == industry)

    # Sorting
    sort_col = getattr(IpoCompany, sort_by, IpoCompany.listing_date)
    if order == "asc":
        query = query.order_by(sort_col.asc())
    else:
        query = query.order_by(sort_col.desc())

    companies = query.all()

    result = []
    mainboard_cnt = 0
    sme_cnt = 0
    running_cnt = 0
    upcoming_cnt = 0
    listed_cnt = 0

    for c in companies:
        # Get the latest score if available
        latest_score = c.scores[0] if c.scores else None

        if min_score and (not latest_score or (latest_score.overall_score or 0) < min_score):
            continue

        d = c.ipo_detail
        ipo_phase = classify_ipo_phase(
            d.ipo_open_date if d else None,
            d.ipo_close_date if d else None,
            d.listing_date if d else c.listing_date,
        )
        if phase and phase.strip().lower() != "all":
            if ipo_phase.upper() != phase.strip().upper():
                continue

        seg = c.segment or "Mainboard"
        if seg.upper() == "SME":
            sme_cnt += 1
        else:
            mainboard_cnt += 1

        if ipo_phase == "OPEN":
            running_cnt += 1
        elif ipo_phase in ("UPCOMING", "LISTING_TODAY"):
            upcoming_cnt += 1
        else:
            listed_cnt += 1

        is_running = ipo_phase == "OPEN"
        is_upcoming = ipo_phase in ("OPEN", "UPCOMING", "LISTING_TODAY")

        company_data = {
            "id": c.id,
            "company_name": c.company_name,
            "ticker": c.ticker,
            "exchange": c.exchange,
            "segment": seg,
            "sector": c.sector,
            "industry": c.industry,
            "listing_date": str(c.listing_date) if c.listing_date else None,
            "calendar_year": c.listing_date.year if c.listing_date else None,
            "current_price": c.current_price,
            "market_cap": c.market_cap,
            "is_active": c.is_active,
            "ipo_phase": ipo_phase,
            "is_running": is_running,
            "is_upcoming": is_upcoming,
        }

        # Add IPO detail summary
        if d:
            company_data["ipo_summary"] = {
                "issue_open_date": str(d.ipo_open_date) if d.ipo_open_date else None,
                "issue_close_date": str(d.ipo_close_date) if d.ipo_close_date else None,
                "price_band_low": d.price_band_low,
                "price_band_high": d.price_band_high,
                "issue_price": d.issue_price,
                "listing_price": d.listing_price,
                "listing_gain_loss_pct": d.listing_gain_loss_pct,
                "issue_size_cr": d.issue_size_cr,
                "fresh_issue_cr": d.fresh_issue_cr,
                "ofs_cr": d.ofs_cr,
                "lot_size": d.lot_size,
                "gmp": d.gmp,
                "listing_day_decision": d.listing_day_decision,
                "subscription_total": d.subscription_total,
                "subscription_qib": d.subscription_qib,
                "subscription_nii": d.subscription_nii,
                "subscription_retail": d.subscription_retail,
            }

        # Add latest score
        if latest_score:
            company_data["score"] = {
                "final_research_score": latest_score.final_research_score or latest_score.overall_score,
                "overall": latest_score.final_research_score or latest_score.overall_score,
                "status": latest_score.research_status,
                "fundamental_quality": latest_score.fundamental_quality_score,
                "business_quality": latest_score.business_quality_score,
                "governance": latest_score.governance_score,
                "valuation": latest_score.valuation_score,
                "ipo_quality": latest_score.ipo_quality_score,
                "risk": latest_score.risk_score,
                "confidence": latest_score.confidence_score,
                "investment_setup": latest_score.investment_setup_score,
                "growth": latest_score.growth_score,
                "profitability": latest_score.profitability_score,
                "cash_flow": latest_score.cash_flow_score,
                "balance_sheet": latest_score.balance_sheet_score,
                "moat": latest_score.moat_score,
                "stability": latest_score.stability_score,
                "is_critical_override": latest_score.is_critical_override,
                "override_reason": latest_score.override_reason,
                "positive_factors": latest_score.positive_factors or [],
                "negative_factors": latest_score.negative_factors or [],
                "warnings": latest_score.warnings or [],
            }

        latest_sent = c.sentiment_snapshots[0] if c.sentiment_snapshots else None
        if latest_sent:
            company_data["sentiment"] = {
                "analyzed_at": str(latest_sent.analyzed_at),
                "overall_sentiment_score": latest_sent.overall_sentiment_score,
                "news_sentiment_score": latest_sent.news_sentiment_score,
                "social_sentiment_score": latest_sent.social_sentiment_score,
                "sentiment_label": latest_sent.sentiment_label,
                "buzz_level": latest_sent.buzz_level,
                "news_count": latest_sent.news_count,
                "social_count": latest_sent.social_count,
                "sources_used": latest_sent.sources_used or [],
                "summary": latest_sent.summary,
                "bull_signals": latest_sent.bull_signals or [],
                "bear_signals": latest_sent.bear_signals or [],
                "sample_items": latest_sent.sample_items or [],
            }

        ma = c.market_analysis
        if ma:
            company_data["buy_analysis"] = {
                "analyzed_at": str(ma.analyzed_at),
                "ipo_phase": ma.ipo_phase,
                "live_price": ma.live_price,
                "price_change_pct": ma.price_change_pct,
                "return_vs_issue_pct": ma.return_vs_issue_pct,
                "return_vs_listing_pct": ma.return_vs_listing_pct,
                "live_pe": ma.live_pe,
                "technical_score": ma.technical_score,
                "technical_stance": ma.technical_stance,
                "rsi_14": ma.rsi_14,
                "fundamental_component": ma.fundamental_component,
                "valuation_component": ma.valuation_component,
                "momentum_component": ma.momentum_component,
                "sentiment_component": ma.sentiment_component,
                "primary_buy_pct": ma.primary_buy_pct,
                "secondary_buy_pct": ma.secondary_buy_pct,
                "buy_percentage": ma.buy_percentage,
                "action_label": ma.action_label,
                "secondary_action": ma.secondary_action,
                "suggested_allocation_pct": ma.suggested_allocation_pct,
                "entry_strategy": ma.entry_strategy,
                "reasons_for": ma.reasons_for or [],
                "reasons_against": ma.reasons_against or [],
                "is_live_refreshed": True,
            }
        else:
            # Instant deterministic baseline Buy % from DB fundamentals + IPO details + sentiment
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
            } if latest_score else {}
            baseline = compute_buy_analysis(
                company_name=c.company_name,
                ticker=c.ticker,
                segment=seg,
                ipo_phase=ipo_phase,
                issue_price=d.issue_price if d else None,
                listing_price=d.listing_price if d else None,
                db_current_price=c.current_price,
                market_cap=c.market_cap,
                gmp_inr=d.gmp if d else None,
                sub_total=d.subscription_total if d else None,
                sub_qib=d.subscription_qib if d else None,
                fresh_issue_cr=d.fresh_issue_cr if d else None,
                ofs_cr=d.ofs_cr if d else None,
                scores=scores_dict,
                sentiment=company_data.get("sentiment"),
            )
            baseline["is_live_refreshed"] = False
            company_data["buy_analysis"] = baseline

        result.append(company_data)

    return {
        "companies": result,
        "total": len(result),
        "counts": {
            "total": len(result),
            "mainboard": mainboard_cnt,
            "sme": sme_cnt,
            "running": running_cnt,
            "upcoming": upcoming_cnt,
            "listed": listed_cnt,
        }
    }


@router.post("/sync-universe")
def sync_ipo_universe(force_refresh: bool = False, db: Session = Depends(get_db)):
    """
    Synchronize all issued Indian Mainboard and SME IPOs,
    populating financial statements, IPO details, and scoring.
    """
    from services.ipo_universe_loader import ingest_full_ipo_universe
    from services.sme_ipo_universe_loader import ingest_sme_ipo_universe
    try:
        res_main = ingest_full_ipo_universe(db, force_refresh=force_refresh)
        res_sme = ingest_sme_ipo_universe(db, force_refresh=force_refresh)
        return {
            "status": "success",
            "mainboard": res_main,
            "sme": res_sme
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))




@router.get("/companies/{company_id}")
def get_company(company_id: int, db: Session = Depends(get_db)):
    """Get detailed company information."""
    company = db.query(IpoCompany).options(
        joinedload(IpoCompany.ipo_detail),
        joinedload(IpoCompany.shareholdings),
        joinedload(IpoCompany.scores),
    ).filter(IpoCompany.id == company_id).first()

    if not company:
        raise HTTPException(status_code=404, detail="Company not found")

    result = {
        "id": company.id,
        "company_name": company.company_name,
        "ticker": company.ticker,
        "isin": company.isin,
        "exchange": company.exchange,
        "sector": company.sector,
        "industry": company.industry,
        "business_description": company.business_description,
        "listing_date": str(company.listing_date),
        "face_value": company.face_value,
        "current_price": company.current_price,
        "market_cap": company.market_cap,
        "is_active": company.is_active,
    }

    # IPO details
    if company.ipo_detail:
        d = company.ipo_detail
        result["ipo_detail"] = {
            "ipo_open_date": str(d.ipo_open_date) if d.ipo_open_date else None,
            "ipo_close_date": str(d.ipo_close_date) if d.ipo_close_date else None,
            "price_band_low": d.price_band_low,
            "price_band_high": d.price_band_high,
            "issue_price": d.issue_price,
            "listing_price": d.listing_price,
            "listing_gain_loss_pct": d.listing_gain_loss_pct,
            "issue_size_cr": d.issue_size_cr,
            "fresh_issue_cr": d.fresh_issue_cr,
            "ofs_cr": d.ofs_cr,
            "lot_size": d.lot_size,
            "promoter_holding_pre_ipo": d.promoter_holding_pre_ipo,
            "promoter_holding_post_ipo": d.promoter_holding_post_ipo,
            "subscription_total": d.subscription_total,
            "subscription_retail": d.subscription_retail,
            "subscription_nii": d.subscription_nii,
            "subscription_qib": d.subscription_qib,
            "use_of_proceeds": d.use_of_proceeds,
        }

    # Shareholding history
    result["shareholdings"] = [
        {
            "as_of_date": str(sh.as_of_date),
            "promoter": sh.promoter_holding,
            "public": sh.public_holding,
            "institutional": sh.institutional_holding,
            "fii": sh.fii_holding,
            "dii": sh.dii_holding,
            "pledge": sh.promoter_pledge,
        }
        for sh in company.shareholdings
    ]

    # Latest score
    if company.scores:
        s = company.scores[0]
        result["score"] = {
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
            "scoring_model_version": s.scoring_model_version or "1.0",
            "is_critical_override": s.is_critical_override,
            "override_reason": s.override_reason,
            "positive_factors": s.positive_factors or [],
            "negative_factors": s.negative_factors or [],
            "warnings": s.warnings or [],
            "details": s.score_details or {},
            "calculated_at": str(s.calculated_at),
        }

    return result


# ═══════════════════════════════════════════════════════════════════════
#  FINANCIAL ENDPOINTS
# ═══════════════════════════════════════════════════════════════════════

@router.get("/companies/{company_id}/financials")
def get_company_financials(
    company_id: int,
    period_type: str = Query("annual", description="annual or quarterly"),
    db: Session = Depends(get_db),
):
    """
    Get financial statements and calculated ratios for a company.
    Returns raw financial data + all computed ratios for each period.
    """
    company = db.query(IpoCompany).filter(IpoCompany.id == company_id).first()
    if not company:
        raise HTTPException(status_code=404, detail="Company not found")

    # Fetch financial data
    incomes = db.query(IncomeStatement).filter(
        IncomeStatement.company_id == company_id,
        IncomeStatement.period_type == period_type,
    ).order_by(IncomeStatement.period_end_date.asc()).all()

    balances = db.query(BalanceSheet).filter(
        BalanceSheet.company_id == company_id,
        BalanceSheet.period_type == period_type,
    ).order_by(BalanceSheet.period_end_date.asc()).all()

    cashflows = db.query(CashFlowStatement).filter(
        CashFlowStatement.company_id == company_id,
        CashFlowStatement.period_type == period_type,
    ).order_by(CashFlowStatement.period_end_date.asc()).all()

    # Build period-keyed data
    periods = []
    for i, inc in enumerate(incomes):
        period_key = str(inc.period_end_date)

        # Find matching balance sheet and cash flow
        bal = next((b for b in balances if str(b.period_end_date) == period_key), None)
        cf = next((c for c in cashflows if str(c.period_end_date) == period_key), None)

        # Build dictionaries for ratio calculation
        inc_dict = {
            "revenue": inc.revenue, "cost_of_revenue": inc.cost_of_revenue,
            "gross_profit": inc.gross_profit, "ebitda": inc.ebitda,
            "depreciation": inc.depreciation, "ebit": inc.ebit,
            "finance_cost": inc.finance_cost, "other_income": inc.other_income,
            "pbt": inc.pbt, "tax": inc.tax, "pat": inc.pat,
            "eps": inc.eps, "shares_outstanding": inc.shares_outstanding,
        }

        bal_dict = {}
        if bal:
            bal_dict = {
                "total_assets": bal.total_assets, "current_assets": bal.current_assets,
                "cash_and_equivalents": bal.cash_and_equivalents, "receivables": bal.receivables,
                "inventory": bal.inventory, "total_liabilities": bal.total_liabilities,
                "current_liabilities": bal.current_liabilities, "total_debt": bal.total_debt,
                "equity": bal.equity,
            }

        cf_dict = {}
        if cf:
            cf_dict = {
                "cfo": cf.cfo, "cfi": cf.cfi, "cff": cf.cff,
                "capex": cf.capex, "fcf": cf.fcf,
            }

        # Previous period for YoY growth
        prev_inc_dict = None
        if i > 0:
            prev = incomes[i - 1]
            prev_inc_dict = {
                "revenue": prev.revenue, "ebitda": prev.ebitda,
                "pat": prev.pat, "eps": prev.eps,
            }

        # Calculate all ratios
        ratios = calculate_all_ratios(
            income=inc_dict, balance=bal_dict, cashflow=cf_dict,
            prev_income=prev_inc_dict,
            price=company.current_price, market_cap=company.market_cap,
        )

        periods.append({
            "period_end_date": period_key,
            "fiscal_year": inc.fiscal_year,
            "quarter": inc.quarter,
            "income_statement": inc_dict,
            "balance_sheet": bal_dict,
            "cash_flow": cf_dict,
            "ratios": {k: round(v, 2) if v is not None else None for k, v in ratios.items()},
        })

    # Calculate multi-year growth metrics
    revenues = [inc.revenue for inc in incomes if inc.revenue is not None]
    pats = [inc.pat for inc in incomes if inc.pat is not None]

    growth_summary = {
        "revenue_cagr_3y": cagr(revenues[0], revenues[-1], len(revenues) - 1) if len(revenues) >= 2 else None,
        "pat_cagr_3y": cagr(pats[0], pats[-1], len(pats) - 1) if len(pats) >= 2 else None,
        "revenue_consistency": growth_consistency(revenues),
        "pat_consistency": growth_consistency(pats),
    }

    # Round growth summary values
    growth_summary = {k: round(v, 2) if v is not None else None for k, v in growth_summary.items()}

    return {
        "company_id": company_id,
        "company_name": company.company_name,
        "period_type": period_type,
        "periods": periods,
        "growth_summary": growth_summary,
        "total_periods": len(periods),
    }


# ═══════════════════════════════════════════════════════════════════════
#  UTILITY ENDPOINTS
# ═══════════════════════════════════════════════════════════════════════

@router.get("/sectors")
def list_sectors(db: Session = Depends(get_db)):
    """Return all unique sectors and industries."""
    companies = db.query(IpoCompany.sector, IpoCompany.industry).distinct().all()
    sectors = {}
    for sector, industry in companies:
        if sector not in sectors:
            sectors[sector] = []
        if industry not in sectors[sector]:
            sectors[sector].append(industry)
    return {"sectors": sectors}


@router.get("/stats")
def get_stats(db: Session = Depends(get_db)):
    """Dashboard statistics."""
    total = db.query(IpoCompany).count()

    # Count by research status
    scores = db.query(IpoScore).all()
    status_counts = {}
    for s in scores:
        status = s.research_status or "UNSCORED"
        status_counts[status] = status_counts.get(status, 0) + 1

    return {
        "total_companies": total,
        "status_breakdown": status_counts,
    }


# ═══════════════════════════════════════════════════════════════════════
#  SCORING & BACKTESTING ENDPOINTS
# ═══════════════════════════════════════════════════════════════════════

@router.get("/scoring/config")
def get_scoring_configuration():
    """Return the active scoring YAML configuration."""
    from services.scoring.base import get_scoring_config
    return get_scoring_config()


@router.post("/companies/{company_id}/recalculate-score")
def recalculate_company_score(company_id: int, db: Session = Depends(get_db)):
    """Recalculate and persist scores for a specific company."""
    from services.scoring_service import score_company_from_db
    try:
        result = score_company_from_db(db, company_id)
        return {
            "status": "success",
            "company_id": company_id,
            "final_score": result["scores"]["final_research_score"],
            "research_status": result["research_status"],
            "scores": result["scores"],
            "explanations": result["explanations"],
        }
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/companies/{company_id}/score-history")
def get_company_score_history(company_id: int, db: Session = Depends(get_db)):
    """Get history of score changes for a company."""
    from models_ipo import ScoreHistory
    history = db.query(ScoreHistory).filter(
        ScoreHistory.company_id == company_id
    ).order_by(ScoreHistory.recorded_at.desc()).all()

    return {
        "company_id": company_id,
        "history": [
            {
                "id": h.id,
                "recorded_at": str(h.recorded_at),
                "scoring_model_version": h.scoring_model_version,
                "final_score": h.final_score or h.overall_score,
                "previous_score": h.previous_score,
                "change": h.change,
                "change_reasons": h.change_reasons,
            }
            for h in history
        ]
    }


@router.post("/companies/{company_id}/backtest")
def run_backtest_for_company(
    company_id: int,
    decision_date: str = Query(..., description="YYYY-MM-DD decision date"),
    db: Session = Depends(get_db)
):
    """
    Run point-in-time historical backtest for a company as of decision_date.
    Uses strictly pre-decision date financial records.
    """
    from datetime import datetime
    from services.scoring.backtesting import run_point_in_time_backtest
    try:
        parsed_date = datetime.strptime(decision_date, "%Y-%m-%d").date()
        result = run_point_in_time_backtest(db, company_id, parsed_date)
        return result
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


# ═══════════════════════════════════════════════════════════════════════
#  TRAINING DATASET v5 ENDPOINTS
# ═══════════════════════════════════════════════════════════════════════

@router.get("/dataset/summary")
def get_training_dataset_summary():
    """Return dataset v5 counts, year breakdown, and leakage control settings."""
    from services.ipo_dataset_trainer import IpoEvidenceResearchModel
    try:
        model = IpoEvidenceResearchModel()
        return model.get_dataset_summary()
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/dataset/companies/{record_id_or_name}")
def analyze_dataset_company(record_id_or_name: str):
    """
    Produce the exact evidence-first structured JSON research assessment
    for a company in the 2024-2026 training universe.
    """
    from services.ipo_dataset_trainer import IpoEvidenceResearchModel
    try:
        model = IpoEvidenceResearchModel()
        return model.analyze_company(record_id_or_name)
    except Exception as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.post("/dataset/train")
def train_and_populate_dataset_features():
    """
    Execute model feature computation and population across the 211 companies,
    writing results into model_features_and_scores.csv.
    """
    from services.ipo_dataset_trainer import IpoEvidenceResearchModel
    try:
        model = IpoEvidenceResearchModel()
        return model.train_and_populate_features()
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ═══════════════════════════════════════════════════════════════════════
#  SHORT-TERM MOMENTUM ENGINE (ENGINE B) ENDPOINTS
# ═══════════════════════════════════════════════════════════════════════

@router.get("/momentum/active")
def get_active_momentum_evaluations(
    last_listed: int = Query(3, ge=0, le=20),
    segment: Optional[str] = None,
    db: Session = Depends(get_db),
):
    """
    Engine B evaluation strictly for IPOs going to list (OPEN/UPCOMING/LISTING_TODAY)
    plus only the last N (default 3) recently listed IPOs.
    """
    from services.momentum.live_momentum import evaluate_active_and_recent_momentum
    try:
        return evaluate_active_and_recent_momentum(
            db,
            last_listed_limit=last_listed,
            segment=segment,
            use_live_regime=True,
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/momentum/benchmark")
def get_momentum_benchmark_results():
    """
    Returns Stage 1 benchmark results for 10 historical IPOs comparing
    Engine A (Fundamentals) vs Engine B (Momentum), Similar IPOs, and Realized 30D Outcomes.
    """
    from services.momentum.outcome_layer import IpoOutcomeLayer
    from services.momentum.features_pre_listing import compute_pre_listing_features
    from services.momentum.similar_ipo_engine import SimilarIpoEngine
    from services.momentum.momentum_engine import IpoMomentumEngine
    from services.momentum.benchmark_data import BENCHMARK_10_IPOS

    try:
        universe_items = []
        for raw in BENCHMARK_10_IPOS:
            outcomes = IpoOutcomeLayer.compute_from_daily_prices(
                record_id=raw["record_id"],
                company=raw["company"],
                issue_price=raw["issue_price"],
                listing_price=raw.get("listing_price"),
                daily_closes=raw["daily_closes"],
            )
            f = compute_pre_listing_features(
                record_id=raw["record_id"],
                company=raw["company"],
                decision_date=raw["decision_date"],
                sector=raw["sector"],
                industry=raw["industry"],
                issue_price=raw["issue_price"],
                issue_size_cr=raw["issue_size_cr"],
                fresh_issue_cr=raw.get("fresh_issue_cr"),
                ofs_cr=raw.get("ofs_cr"),
                promoter_holding_pct=raw.get("promoter_holding_pct"),
                sub_total_x=raw.get("sub_total_x"),
                sub_qib_x=raw.get("sub_qib_x"),
                sub_nii_x=raw.get("sub_nii_x"),
                sub_retail_x=raw.get("sub_retail_x"),
                pe_ipo=raw.get("pe_ipo"),
                peer_pe=raw.get("peer_pe"),
                ev_ebitda_ipo=raw.get("ev_ebitda_ipo"),
                peer_ev_ebitda=raw.get("peer_ev_ebitda"),
                rev_cagr=raw.get("rev_cagr"),
                pat_cagr=raw.get("pat_cagr"),
                roce=raw.get("roce"),
                fund_score=raw.get("fund_score"),
                gov_score=raw.get("gov_score"),
                risk_sc=raw.get("risk_sc"),
                conf_sc=raw.get("conf_sc"),
                mkt_regime=raw.get("mkt_regime", "NEUTRAL"),
                mkt_score=raw.get("mkt_score", 50.0),
                vix=raw.get("vix"),
                sec_regime=raw.get("sec_regime", "INLINE"),
                sec_score=raw.get("sec_score", 50.0),
                sec_rel_strength=raw.get("sec_rel_strength"),
            )
            universe_items.append({
                "features": f.to_dict(),
                "features_obj": f,
                "outcomes": outcomes.to_dict(),
                "outcomes_obj": outcomes,
            })

        universe_items.sort(key=lambda x: x["features"]["decision_date"])

        evaluations = []
        for item in universe_items:
            f = item["features_obj"]
            out = item["outcomes_obj"]
            similar_summary = SimilarIpoEngine.compute_similarity(f.to_dict(), universe_items, top_k=3)
            assessment = IpoMomentumEngine.evaluate(f, similar_summary)

            evaluations.append({
                "features": f.to_dict(),
                "momentum": assessment.to_dict(),
                "outcomes": out.to_dict(),
            })

        return {
            "total_evaluated": len(evaluations),
            "benchmark_cohort": "Stage 1: 10 Verified 2024 Indian Mainboard IPOs",
            "evaluations": evaluations,
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ═══════════════════════════════════════════════════════════════════════
#  LIVE RUNNING IPO SYNC, SENTIMENT & SECONDARY BUY-% ENDPOINTS
# ═══════════════════════════════════════════════════════════════════════

@router.post("/sync-live")
def sync_live_ipos_endpoint(
    analyze_top: int = Query(15, ge=1, le=50),
    db: Session = Depends(get_db),
):
    """
    Collect live running & upcoming IPOs (NSE + InvestorGain), refresh curated baseline,
    and run live Secondary Market + Sentiment Buy-% analysis for top active/recent IPOs.
    """
    from services.live_ipo_collector import sync_live_running_ipos
    from services.upcoming_ipos_sync import sync_upcoming_and_dated_ipos
    from services.ipo_buy_engine import batch_analyze_active_and_recent

    try:
        live_res = sync_live_running_ipos(db, timeout=8)
        curated_res = sync_upcoming_and_dated_ipos(db)
        batch_res = batch_analyze_active_and_recent(
            db,
            limit=analyze_top,
            refresh_live_market=True,
            refresh_sentiment=False,
        )
        return {
            "status": "success",
            "live_sync": live_res,
            "curated_sync": curated_res,
            "buy_analysis_batch": batch_res,
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/companies/{company_id}/sentiment")
def get_company_sentiment(
    company_id: int,
    force_refresh: bool = False,
    db: Session = Depends(get_db),
):
    """Fetch or compute News + Social Media sentiment analysis for an IPO company."""
    from services.ipo_sentiment_service import analyze_and_store_ipo_sentiment
    try:
        return analyze_and_store_ipo_sentiment(db, company_id, force_refresh=force_refresh)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/companies/{company_id}/analyze")
def run_full_buy_analysis(
    company_id: int,
    force_sentiment: bool = True,
    db: Session = Depends(get_db),
):
    """
    Run full live Secondary Market + Primary IPO Buy-% analysis for a company:
    refreshes live NSE/BSE price & TA, fetches News + Social Media sentiment,
    and recomputes Primary & Secondary Market Buy %.
    """
    from services.ipo_buy_engine import analyze_company_buy_opportunity
    try:
        return analyze_company_buy_opportunity(
            db,
            company_id,
            refresh_live_market=True,
            refresh_sentiment=force_sentiment,
        )
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/analyze-active")
def analyze_active_ipos(
    limit: int = Query(15, ge=1, le=50),
    force_sentiment: bool = False,
    db: Session = Depends(get_db),
):
    """Batch-analyze live prices, sentiment, and Buy % for active & recently listed IPOs."""
    from services.ipo_buy_engine import batch_analyze_active_and_recent
    try:
        return batch_analyze_active_and_recent(
            db,
            limit=limit,
            refresh_live_market=True,
            refresh_sentiment=force_sentiment,
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))





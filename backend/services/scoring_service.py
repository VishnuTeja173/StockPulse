# ──────────────────────────────────────────────────────────────────────
# IPO Research Platform – Database Scoring Service
# Orchestrates scoring calculations, database persistence, and score history
# ──────────────────────────────────────────────────────────────────────

from datetime import datetime
from typing import Dict, Any, List, Optional
from sqlalchemy.orm import Session
from models_ipo import (
    IpoCompany, IpoDetail, IncomeStatement, BalanceSheet,
    CashFlowStatement, Shareholding, IpoScore, ScoreHistory
)
from services.financial_engine import (
    calculate_all_ratios,
    cagr,
    yoy_growth
)
from services.scoring.final_score import compute_all_ipo_scores, MODEL_VERSION


def score_company_from_db(db: Session, company_id: int) -> Dict[str, Any]:
    """
    Loads all company financial statements, IPO details, and shareholdings from the DB,
    computes all 10 independent scores, updates/creates IpoScore,
    and appends a ScoreHistory record if changed.
    """
    company = db.query(IpoCompany).filter(IpoCompany.id == company_id).first()
    if not company:
        raise ValueError(f"Company ID {company_id} not found")

    incomes = db.query(IncomeStatement).filter(
        IncomeStatement.company_id == company_id,
        IncomeStatement.period_type == "annual",
    ).order_by(IncomeStatement.period_end_date.asc()).all()

    balances = db.query(BalanceSheet).filter(
        BalanceSheet.company_id == company_id,
        BalanceSheet.period_type == "annual",
    ).order_by(BalanceSheet.period_end_date.asc()).all()

    cashflows = db.query(CashFlowStatement).filter(
        CashFlowStatement.company_id == company_id,
        CashFlowStatement.period_type == "annual",
    ).order_by(CashFlowStatement.period_end_date.asc()).all()

    shareholdings = db.query(Shareholding).filter(
        Shareholding.company_id == company_id
    ).order_by(Shareholding.as_of_date.desc()).all()

    latest_sh = shareholdings[0] if shareholdings else None
    prev_sh = shareholdings[1] if len(shareholdings) > 1 else None

    ipo_detail = company.ipo_detail

    # Extract historical vectors
    rev_hist = [inc.revenue for inc in incomes if inc.revenue is not None]
    pat_hist = [inc.pat for inc in incomes if inc.pat is not None]
    eps_hist = [inc.eps for inc in incomes if inc.eps is not None]
    cfo_hist = [cf.cfo for cf in cashflows if cf.cfo is not None]
    fcf_hist = [cf.fcf for cf in cashflows if cf.fcf is not None]
    margin_hist = []
    debt_hist = [bal.total_debt for bal in balances if bal.total_debt is not None]

    for inc in incomes:
        if inc.revenue and inc.ebitda and inc.revenue > 0:
            margin_hist.append((inc.ebitda / inc.revenue) * 100)

    # Multi-year CAGRs
    rev_cagr_3y = cagr(rev_hist[0], rev_hist[-1], len(rev_hist) - 1) if len(rev_hist) >= 2 else None
    pat_cagr_3y = cagr(pat_hist[0], pat_hist[-1], len(pat_hist) - 1) if len(pat_hist) >= 2 else None
    eps_cagr_3y = cagr(eps_hist[0], eps_hist[-1], len(eps_hist) - 1) if len(eps_hist) >= 2 else None

    latest_rev_yoy = yoy_growth(rev_hist[-1], rev_hist[-2]) if len(rev_hist) >= 2 else None
    latest_pat_yoy = yoy_growth(pat_hist[-1], pat_hist[-2]) if len(pat_hist) >= 2 else None

    # Latest period statements & ratios
    latest_inc = incomes[-1] if incomes else None
    latest_bal = balances[-1] if balances else None
    latest_cf = cashflows[-1] if cashflows else None

    inc_dict = latest_inc.__dict__ if latest_inc else {}
    bal_dict = latest_bal.__dict__ if latest_bal else {}
    cf_dict = latest_cf.__dict__ if latest_cf else {}

    ratios = calculate_all_ratios(
        income=inc_dict,
        balance=bal_dict,
        cashflow=cf_dict,
        price=company.current_price,
        market_cap=company.market_cap,
    )

    # Multi-year average CFO / PAT
    cfo_pat_vals = []
    for inc, cf in zip(incomes, cashflows):
        if inc.pat and cf.cfo and inc.pat > 0:
            cfo_pat_vals.append((cf.cfo / inc.pat) * 100)
    cfo_pat_avg = (sum(cfo_pat_vals) / len(cfo_pat_vals)) if cfo_pat_vals else None

    # Promoter change
    sh_change = None
    if latest_sh and prev_sh and latest_sh.promoter_holding and prev_sh.promoter_holding:
        sh_change = latest_sh.promoter_holding - prev_sh.promoter_holding

    # Calculate peer median PE from companies in same sector
    peer_pes = [
        c.current_price / inc.eps
        for c in db.query(IpoCompany).filter(IpoCompany.sector == company.sector, IpoCompany.id != company.id).all()
        for inc in c.income_statements[-1:]
        if c.current_price and inc.eps and inc.eps > 0
    ]
    peer_median_pe = (sorted(peer_pes)[len(peer_pes) // 2]) if peer_pes else None

    # Previous scores for stability tracking
    old_score_rows = db.query(ScoreHistory).filter(
        ScoreHistory.company_id == company_id
    ).order_by(ScoreHistory.recorded_at.asc()).all()
    prev_scores_list = [row.final_score for row in old_score_rows if row.final_score is not None]

    # Run master scoring algorithm
    result = compute_all_ipo_scores(
        sector=company.sector,
        revenue_cagr_3y=rev_cagr_3y,
        pat_cagr_3y=pat_cagr_3y,
        eps_cagr_3y=eps_cagr_3y,
        latest_rev_yoy=latest_rev_yoy,
        latest_pat_yoy=latest_pat_yoy,
        revenue_growth_history=rev_hist,
        pat_growth_history=pat_hist,
        roce=ratios.get("roce"),
        roe=ratios.get("roe"),
        ebitda_margin=ratios.get("ebitda_margin"),
        pat_margin=ratios.get("pat_margin"),
        gross_margin=ratios.get("gross_margin"),
        margin_history=margin_hist,
        cfo_to_pat_avg=cfo_pat_avg,
        fcf_history=fcf_hist,
        cfo_history=cfo_hist,
        pat_history=pat_hist,
        latest_cfo=latest_cf.cfo if latest_cf else None,
        latest_pat=latest_inc.pat if latest_inc else None,
        latest_fcf=latest_cf.fcf if latest_cf else None,
        receivable_days=ratios.get("receivable_days"),
        inventory_days=ratios.get("inventory_days"),
        cash_conversion_cycle=ratios.get("cash_conversion_cycle"),
        capex_to_revenue=ratios.get("capex_to_revenue"),
        debt_to_equity=ratios.get("debt_to_equity"),
        net_debt_to_ebitda=ratios.get("ev_to_ebitda"),
        interest_coverage=ratios.get("interest_coverage"),
        current_ratio=ratios.get("current_ratio"),
        debt_history=debt_hist,
        equity=latest_bal.equity if latest_bal else None,
        ebitda=latest_inc.ebitda if latest_inc else None,
        promoter_holding=latest_sh.promoter_holding if latest_sh else None,
        promoter_pledge_pct=latest_sh.promoter_pledge if latest_sh else 0.0,
        promoter_holding_change=sh_change,
        pe_ratio=ratios.get("pe_ratio"),
        ev_ebitda=ratios.get("ev_to_ebitda"),
        price_to_sales=ratios.get("price_to_sales"),
        peer_median_pe=peer_median_pe,
        fresh_issue_cr=ipo_detail.fresh_issue_cr if ipo_detail else None,
        ofs_cr=ipo_detail.ofs_cr if ipo_detail else None,
        issue_size_cr=ipo_detail.issue_size_cr if ipo_detail else None,
        issue_price=ipo_detail.issue_price if ipo_detail else None,
        listing_price=ipo_detail.listing_price if ipo_detail else None,
        use_of_proceeds=ipo_detail.use_of_proceeds if ipo_detail else None,
        subscription_qib=ipo_detail.subscription_qib if ipo_detail else None,
        years_track_record=len(incomes),
        previous_scores=prev_scores_list,
    )

    scores = result["scores"]
    final_score = scores["final_research_score"]

    # Retrieve existing IpoScore row or create new
    existing_score = db.query(IpoScore).filter(IpoScore.company_id == company_id).first()
    previous_score_val = existing_score.final_research_score if existing_score else None

    if not existing_score:
        existing_score = IpoScore(company_id=company_id)
        db.add(existing_score)

    existing_score.calculated_at = datetime.utcnow()
    existing_score.scoring_model_version = MODEL_VERSION
    existing_score.final_research_score = final_score
    existing_score.overall_score = final_score
    existing_score.investment_setup_score = scores["investment_setup_score"]
    existing_score.fundamental_quality_score = scores["fundamental_quality_score"]
    existing_score.business_quality_score = scores["business_quality_score"]
    existing_score.governance_score = scores["governance_score"]
    existing_score.valuation_score = scores["valuation_score"]
    existing_score.ipo_quality_score = scores["ipo_quality_score"]
    existing_score.risk_score = scores["risk_score"]
    existing_score.confidence_score = scores["confidence_score"]
    existing_score.growth_score = scores["growth_score"]
    existing_score.profitability_score = scores["profitability_score"]
    existing_score.cash_flow_score = scores["cash_flow_score"]
    existing_score.balance_sheet_score = scores["balance_sheet_score"]
    existing_score.moat_score = scores["moat_score"]
    existing_score.stability_score = scores["stability_score"]
    existing_score.research_status = result["research_status"]
    existing_score.is_critical_override = result["is_critical_override"]
    existing_score.override_reason = result["override_reason"]
    existing_score.positive_factors = result["explanations"]["positive_factors"]
    existing_score.negative_factors = result["explanations"]["negative_factors"]
    existing_score.warnings = result["explanations"]["warnings"]
    existing_score.score_details = result["details"]

    # Record ScoreHistory snapshot
    score_change = (final_score - previous_score_val) if previous_score_val is not None else 0.0
    history_entry = ScoreHistory(
        company_id=company_id,
        recorded_at=datetime.utcnow(),
        scoring_model_version=MODEL_VERSION,
        final_score=final_score,
        overall_score=final_score,
        previous_score=previous_score_val,
        change=round(score_change, 2),
        change_reasons={
            "positive": result["explanations"]["positive_factors"][:3],
            "negative": result["explanations"]["negative_factors"][:3],
            "warnings": result["explanations"]["warnings"][:3],
        }
    )
    db.add(history_entry)

    db.commit()
    db.refresh(existing_score)

    return result


def score_all_companies(db: Session) -> Dict[str, Any]:
    """
    Batch recalculate and persist scores for all IPO companies.
    """
    companies = db.query(IpoCompany).all()
    results = {}
    for c in companies:
        try:
            res = score_company_from_db(db, c.id)
            results[c.ticker] = {
                "name": c.company_name,
                "score": res["scores"]["final_research_score"],
                "status": res["research_status"],
            }
        except Exception as e:
            results[c.ticker] = {"error": str(e)}

    return {"total": len(companies), "scored": results}

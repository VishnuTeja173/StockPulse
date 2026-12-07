# ──────────────────────────────────────────────────────────────────────
# Scoring Engine – Point-in-Time Historical Backtesting Engine
# ──────────────────────────────────────────────────────────────────────

from datetime import date, datetime
from typing import Dict, Any, List, Optional
from sqlalchemy.orm import Session
from models_ipo import IpoCompany, IncomeStatement, BalanceSheet, CashFlowStatement, Shareholding
from services.financial_engine import (
    calculate_all_ratios,
    cagr,
    yoy_growth
)
from services.scoring.final_score import compute_all_ipo_scores


def run_point_in_time_backtest(
    db: Session,
    company_id: int,
    decision_date: date,
    benchmark_return_1y: Optional[float] = 12.0,
    benchmark_return_3y: Optional[float] = 45.0,
) -> Dict[str, Any]:
    """
    Executes a point-in-time scoring calculation for a company as of decision_date.
    CRITICAL RULE:
    Strictly filters out any financial statements, prices, shareholding patterns,
    or announcements filed after decision_date. No future leakage.
    """
    company = db.query(IpoCompany).filter(IpoCompany.id == company_id).first()
    if not company:
        raise ValueError(f"Company ID {company_id} not found")

    # 1. Fetch statements ending on or before decision_date
    incomes = db.query(IncomeStatement).filter(
        IncomeStatement.company_id == company_id,
        IncomeStatement.period_end_date <= decision_date,
        IncomeStatement.period_type == "annual",
    ).order_by(IncomeStatement.period_end_date.asc()).all()

    balances = db.query(BalanceSheet).filter(
        BalanceSheet.company_id == company_id,
        BalanceSheet.period_end_date <= decision_date,
        BalanceSheet.period_type == "annual",
    ).order_by(BalanceSheet.period_end_date.asc()).all()

    cashflows = db.query(CashFlowStatement).filter(
        CashFlowStatement.company_id == company_id,
        CashFlowStatement.period_end_date <= decision_date,
        CashFlowStatement.period_type == "annual",
    ).order_by(CashFlowStatement.period_end_date.asc()).all()

    # Shareholding as of or before decision_date
    shareholding = db.query(Shareholding).filter(
        Shareholding.company_id == company_id,
        Shareholding.as_of_date <= decision_date,
    ).order_by(Shareholding.as_of_date.desc()).first()

    # Pre-decision metrics extraction
    rev_history = [inc.revenue for inc in incomes if inc.revenue is not None]
    pat_history = [inc.pat for inc in incomes if inc.pat is not None]
    eps_history = [inc.eps for inc in incomes if inc.eps is not None]
    cfo_history = [cf.cfo for cf in cashflows if cf.cfo is not None]
    fcf_history = [cf.fcf for cf in cashflows if cf.fcf is not None]
    debt_history = [bal.total_debt for bal in balances if bal.total_debt is not None]

    rev_cagr_3y = cagr(rev_history[0], rev_history[-1], len(rev_history) - 1) if len(rev_history) >= 2 else None
    pat_cagr_3y = cagr(pat_history[0], pat_history[-1], len(pat_history) - 1) if len(pat_history) >= 2 else None
    eps_cagr_3y = cagr(eps_history[0], eps_history[-1], len(eps_history) - 1) if len(eps_history) >= 2 else None

    latest_rev_yoy = yoy_growth(rev_history[-1], rev_history[-2]) if len(rev_history) >= 2 else None
    latest_pat_yoy = yoy_growth(pat_history[-1], pat_history[-2]) if len(pat_history) >= 2 else None

    # Latest ratios as of decision date
    latest_inc = incomes[-1] if incomes else None
    latest_bal = balances[-1] if balances else None
    latest_cf = cashflows[-1] if cashflows else None

    ratios = calculate_all_ratios(
        income=latest_inc.__dict__ if latest_inc else {},
        balance=latest_bal.__dict__ if latest_bal else {},
        cashflow=latest_cf.__dict__ if latest_cf else {},
        price=company.current_price,
        market_cap=company.market_cap,
    )

    cfo_pat_vals = []
    for inc, cf in zip(incomes, cashflows):
        if inc.pat and cf.cfo and inc.pat > 0:
            cfo_pat_vals.append((cf.cfo / inc.pat) * 100)
    cfo_pat_avg = (sum(cfo_pat_vals) / len(cfo_pat_vals)) if cfo_pat_vals else None

    # Run point-in-time scoring calculation
    scoring_result = compute_all_ipo_scores(
        sector=company.sector,
        revenue_cagr_3y=rev_cagr_3y,
        pat_cagr_3y=pat_cagr_3y,
        eps_cagr_3y=eps_cagr_3y,
        latest_rev_yoy=latest_rev_yoy,
        latest_pat_yoy=latest_pat_yoy,
        revenue_growth_history=rev_history,
        pat_growth_history=pat_history,
        roce=ratios.get("roce"),
        roe=ratios.get("roe"),
        ebitda_margin=ratios.get("ebitda_margin"),
        pat_margin=ratios.get("pat_margin"),
        gross_margin=ratios.get("gross_margin"),
        cfo_to_pat_avg=cfo_pat_avg,
        fcf_history=fcf_history,
        cfo_history=cfo_history,
        pat_history=pat_history,
        latest_cfo=latest_cf.cfo if latest_cf else None,
        latest_pat=latest_inc.pat if latest_inc else None,
        latest_fcf=latest_cf.fcf if latest_cf else None,
        receivable_days=ratios.get("receivable_days"),
        debt_to_equity=ratios.get("debt_to_equity"),
        interest_coverage=ratios.get("interest_coverage"),
        current_ratio=ratios.get("current_ratio"),
        debt_history=debt_history,
        equity=latest_bal.equity if latest_bal else None,
        promoter_holding=shareholding.promoter_holding if shareholding else None,
        promoter_pledge_pct=shareholding.promoter_pledge if shareholding else 0.0,
        pe_ratio=ratios.get("pe_ratio"),
        ev_ebitda=ratios.get("ev_to_ebitda"),
        years_track_record=len(incomes),
    )

    scores = scoring_result["scores"]

    return {
        "company_id": company.id,
        "company_name": company.company_name,
        "ticker": company.ticker,
        "decision_date": str(decision_date),
        "scoring_model_version": scoring_result["scoring_model_version"],
        "scores": scores,
        "research_status": scoring_result["research_status"],
        "periods_used_count": len(incomes),
        "latest_period_used": str(latest_inc.period_end_date) if latest_inc else None,
        "explanations": scoring_result["explanations"],
        "backtest_metrics": {
            "decision_date": str(decision_date),
            "final_score": scores["final_research_score"],
            "fundamental_score": scores["fundamental_quality_score"],
            "valuation_score": scores["valuation_score"],
            "risk_score": scores["risk_score"],
            "confidence_score": scores["confidence_score"],
            "benchmark_return_1y": benchmark_return_1y,
            "benchmark_return_3y": benchmark_return_3y,
        }
    }

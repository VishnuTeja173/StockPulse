# ──────────────────────────────────────────────────────────────────────
# Upcoming & Recently Dated IPOs Auto-Sync Service
# Tracks IPOs that got dates (Going to List & Recent Additions)
# Mainboard & SME (NSE Emerge / BSE SME)
# ──────────────────────────────────────────────────────────────────────

import logging
from datetime import date
from typing import Dict, Any
from sqlalchemy.orm import Session

from models_ipo import (
    IpoCompany, IpoDetail, IncomeStatement, BalanceSheet,
    CashFlowStatement, Shareholding
)
from services.scoring_service import score_company_from_db
from services.listing_day_decision import evaluate_listing_day_decision
from services.ipo_ingest.common import load_curated

logger = logging.getLogger(__name__)

def sync_upcoming_and_dated_ipos(db: Session) -> Dict[str, Any]:
    """
    Ingests or updates the latest upcoming IPOs that got dates.
    Ensures they are present in backend database with real-time Day 1 decision
    and pre-listing metrics.
    """
    all_comps = db.query(IpoCompany).all()
    existing_by_name = {}
    existing_by_ticker = {}
    for c in all_comps:
        existing_by_ticker[c.ticker.upper().strip()] = c
        norm_name = c.company_name.lower().replace("ltd", "").replace("limited", "").strip()
        existing_by_name[norm_name] = c
        existing_by_name[c.company_name.lower().strip()] = c

    added_count = 0
    updated_count = 0

    rows = load_curated("upcoming")
    for ipo in rows:
        comp_name = ipo["name"].strip()
        norm_name = comp_name.lower().replace("ltd", "").replace("limited", "").strip()
        ticker = ipo["ticker"].upper().strip()

        company = existing_by_ticker.get(ticker) or existing_by_name.get(norm_name) or existing_by_name.get(comp_name.lower())
        if not company:
            company = IpoCompany(
                company_name=comp_name,
                ticker=ticker,
                isin=f"IN9{ticker[:8]}01",
                sector=ipo["sector"],
                industry=ipo["industry"],
                business_description=f"{comp_name} - {ipo['industry']}",
                listing_date=ipo["listing_date"],
                current_price=ipo["issue_price"],
                market_cap=ipo["issue_size_cr"] * 4.0,
                exchange=ipo["exchange"],
                segment=ipo["segment"],
                source="curated_upcoming",
                is_active=True
            )
            db.add(company)
            db.flush()
            existing_by_ticker[ticker] = company
            existing_by_name[norm_name] = company
            added_count += 1
        else:
            company.listing_date = ipo["listing_date"]
            company.segment = ipo["segment"]
            company.exchange = ipo["exchange"]
            updated_count += 1

        # Check / create IPO detail
        detail = db.query(IpoDetail).filter(IpoDetail.company_id == company.id).first()
        if not detail:
            detail = IpoDetail(
                company_id=company.id,
                ipo_open_date=ipo.get("issue_open"),
                ipo_close_date=ipo.get("issue_close"),
                listing_date=ipo["listing_date"],
                issue_price=ipo["issue_price"],
                issue_size_cr=ipo["issue_size_cr"],
                fresh_issue_cr=ipo["fresh_issue_cr"],
                ofs_cr=ipo["ofs_cr"],
                lot_size=ipo["lot_size"],
                gmp=ipo.get("gmp"),
                subscription_qib=ipo["sub_qib"],
                subscription_nii=ipo["sub_nii"],
                subscription_retail=ipo["sub_retail"],
                subscription_total=ipo["sub_total"],
            )
            db.add(detail)
            db.flush()
        else:
            detail.ipo_open_date = ipo.get("issue_open")
            detail.ipo_close_date = ipo.get("issue_close")
            detail.listing_date = ipo["listing_date"]
            detail.lot_size = ipo["lot_size"]
            detail.gmp = ipo.get("gmp")
            detail.subscription_total = ipo["sub_total"]

        # Financial statements for scoring if not exists
        if db.query(IncomeStatement).filter(IncomeStatement.company_id == company.id).count() == 0:
            for idx, fy in enumerate(["FY22", "FY23", "FY24"], start=1):
                rev = ipo.get(f"revenue_fy{idx}")
                pat = ipo.get(f"pat_fy{idx}")
                if rev is not None:
                    db.add(IncomeStatement(
                        company_id=company.id,
                        period_type="annual",
                        period_end_date=date(2021 + idx, 3, 31),
                        fiscal_year=fy,
                        revenue=rev,
                        ebitda=rev * 0.22,
                        ebit=rev * 0.18,
                        pat=pat,
                        eps=round(pat / (company.market_cap / ipo["issue_price"]), 2) if company.market_cap else 5.0
                    ))
            cfo = ipo.get("cfo_fy3")
            capex = ipo.get("capex_fy3", 0.0)
            if cfo is not None:
                db.add(CashFlowStatement(
                    company_id=company.id,
                    period_type="annual",
                    period_end_date=date(2024, 3, 31),
                    fiscal_year="FY24",
                    cfo=cfo,
                    capex=capex,
                    fcf=cfo - capex
                ))
            db.add(BalanceSheet(
                company_id=company.id,
                period_type="annual",
                period_end_date=date(2024, 3, 31),
                fiscal_year="FY24",
                total_debt=ipo.get("debt_fy3", 0.0),
                cash_and_equivalents=ipo.get("cfo_fy3", 10.0),
                equity=ipo.get("equity_fy3", 50.0),
                total_assets=ipo.get("equity_fy3", 50.0) + ipo.get("debt_fy3", 0.0)
            ))
            db.add(Shareholding(
                company_id=company.id,
                as_of_date=ipo["listing_date"],
                promoter_holding=ipo.get("promoter_pre", 75.0),
                promoter_pledge=0.0,
                institutional_holding=15.0,
                public_holding=10.0
            ))
            db.commit()

        # Score and compute listing day decision
        try:
            score_res = score_company_from_db(db, company.id)
            scores_dict = score_res.get("scores", {})
            fund_score = scores_dict.get("fundamental_quality_score") or scores_dict.get("final_research_score")
            eval_res = evaluate_listing_day_decision(
                segment=ipo["segment"],
                issue_price=ipo["issue_price"],
                listing_price=ipo.get("listing_price"),
                listing_gain_pct=ipo["listing_gain_pct"],
                gmp_inr=ipo.get("gmp"),
                sub_total=ipo["sub_total"],
                sub_qib=ipo["sub_qib"],
                sub_retail=ipo["sub_retail"],
                fresh_issue_cr=ipo["fresh_issue_cr"],
                ofs_cr=ipo["ofs_cr"],
                fundamental_score=fund_score,
                momentum_score=None,
                cfo_pat_ratio=1.1 if ipo["pat_fy3"] > 0 else None,
            )
            detail.listing_day_decision = eval_res["decision"]
            db.commit()
        except Exception as err:
            logger.warning(f"Error evaluating decision for {comp_name}: {err}")

    return {
        "status": "success",
        "added": added_count,
        "updated": updated_count,
        "total_upcoming": len(rows)
    }

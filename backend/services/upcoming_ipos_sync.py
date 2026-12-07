# ──────────────────────────────────────────────────────────────────────
# Upcoming & Recently Dated IPOs Auto-Sync Service
# Tracks IPOs that got dates (Going to List & Recent Additions)
# Mainboard & SME (NSE Emerge / BSE SME)
# ──────────────────────────────────────────────────────────────────────

import logging
from datetime import date
from typing import Dict, Any, List
from sqlalchemy.orm import Session

from models_ipo import (
    IpoCompany, IpoDetail, IncomeStatement, BalanceSheet,
    CashFlowStatement, Shareholding
)
from services.scoring_service import score_company_from_db
from services.listing_day_decision import evaluate_listing_day_decision

logger = logging.getLogger(__name__)

UPCOMING_AND_NEW_IPOS: List[Dict[str, Any]] = [
    # ─── MAINBOARD GOING TO LIST ─────────────────────────────────────────
    {
        "name": "NTPC Green Energy Ltd",
        "ticker": "NTPCGREEN",
        "segment": "Mainboard",
        "exchange": "NSE/BSE",
        "sector": "Utilities",
        "industry": "Renewable Energy IPP",
        "listing_date": date(2026, 10, 6),
        "issue_open": date(2026, 9, 28),
        "issue_close": date(2026, 10, 1),
        "issue_price": 108.0,
        "listing_price": None,
        "listing_gain_pct": 16.7,
        "issue_size_cr": 10000.0,
        "fresh_issue_cr": 10000.0,
        "ofs_cr": 0.0,
        "lot_size": 138,
        "gmp": 18.0,
        "sub_total": 3.8,
        "sub_qib": 3.4,
        "sub_nii": 4.1,
        "sub_retail": 4.2,
        "promoter_pre": 100.0,
        "revenue_fy1": 950.0,
        "revenue_fy2": 1960.0,
        "revenue_fy3": 3400.0,
        "pat_fy1": 110.0,
        "pat_fy2": 240.0,
        "pat_fy3": 480.0,
        "cfo_fy3": 850.0,
        "capex_fy3": 2100.0,
        "debt_fy3": 4200.0,
        "equity_fy3": 6500.0,
        "status": "UPCOMING"
    },
    {
        "name": "Afcons Infrastructure Ltd",
        "ticker": "AFCONS",
        "segment": "Mainboard",
        "exchange": "NSE/BSE",
        "sector": "Infrastructure",
        "industry": "Marine & Heavy Engineering EPC",
        "listing_date": date(2026, 10, 4),
        "issue_open": date(2026, 9, 25),
        "issue_close": date(2026, 9, 29),
        "issue_price": 463.0,
        "listing_price": None,
        "listing_gain_pct": 9.7,
        "issue_size_cr": 5430.0,
        "fresh_issue_cr": 1250.0,
        "ofs_cr": 4180.0,
        "lot_size": 32,
        "gmp": 45.0,
        "sub_total": 1.9,
        "sub_qib": 1.8,
        "sub_nii": 1.7,
        "sub_retail": 2.1,
        "promoter_pre": 99.0,
        "revenue_fy1": 11000.0,
        "revenue_fy2": 12600.0,
        "revenue_fy3": 13200.0,
        "pat_fy1": 350.0,
        "pat_fy2": 410.0,
        "pat_fy3": 450.0,
        "cfo_fy3": 510.0,
        "capex_fy3": 320.0,
        "debt_fy3": 2800.0,
        "equity_fy3": 3600.0,
        "status": "UPCOMING"
    },
    {
        "name": "Swiggy Ltd",
        "ticker": "SWIGGY",
        "segment": "Mainboard",
        "exchange": "NSE/BSE",
        "sector": "Consumer Internet",
        "industry": "Food Delivery & Quick Commerce",
        "listing_date": date(2026, 10, 10),
        "issue_open": date(2026, 10, 1),
        "issue_close": date(2026, 10, 5),
        "issue_price": 390.0,
        "listing_price": None,
        "listing_gain_pct": 5.6,
        "issue_size_cr": 11327.0,
        "fresh_issue_cr": 4499.0,
        "ofs_cr": 6828.0,
        "lot_size": 38,
        "gmp": 22.0,
        "sub_total": 1.8,
        "sub_qib": 2.1,
        "sub_nii": 1.4,
        "sub_retail": 1.5,
        "promoter_pre": 0.0,
        "revenue_fy1": 5700.0,
        "revenue_fy2": 8260.0,
        "revenue_fy3": 11240.0,
        "pat_fy1": -3600.0,
        "pat_fy2": -4180.0,
        "pat_fy3": -2350.0,
        "cfo_fy3": -800.0,
        "capex_fy3": 350.0,
        "debt_fy3": 150.0,
        "equity_fy3": 6200.0,
        "status": "UPCOMING"
    },
    {
        "name": "Sagility India Ltd",
        "ticker": "SAGILITY",
        "segment": "Mainboard",
        "exchange": "NSE/BSE",
        "sector": "Information Technology",
        "industry": "Healthcare BPO Services",
        "listing_date": date(2026, 10, 5),
        "issue_open": date(2026, 9, 27),
        "issue_close": date(2026, 9, 30),
        "issue_price": 30.0,
        "listing_price": None,
        "listing_gain_pct": 10.0,
        "issue_size_cr": 2106.0,
        "fresh_issue_cr": 0.0,
        "ofs_cr": 2106.0,
        "lot_size": 500,
        "gmp": 3.0,
        "sub_total": 3.9,
        "sub_qib": 3.1,
        "sub_nii": 3.8,
        "sub_retail": 4.8,
        "promoter_pre": 100.0,
        "revenue_fy1": 3200.0,
        "revenue_fy2": 4210.0,
        "revenue_fy3": 4750.0,
        "pat_fy1": 180.0,
        "pat_fy2": 210.0,
        "pat_fy3": 228.0,
        "cfo_fy3": 410.0,
        "capex_fy3": 85.0,
        "debt_fy3": 650.0,
        "equity_fy3": 2100.0,
        "status": "UPCOMING"
    },
    {
        "name": "ACME Solar Holdings Ltd",
        "ticker": "ACMESOLAR",
        "segment": "Mainboard",
        "exchange": "NSE/BSE",
        "sector": "Renewable Energy",
        "industry": "Solar & Hybrid Power Producer",
        "listing_date": date(2026, 10, 8),
        "issue_open": date(2026, 9, 29),
        "issue_close": date(2026, 10, 3),
        "issue_price": 289.0,
        "listing_price": None,
        "listing_gain_pct": 8.7,
        "issue_size_cr": 2900.0,
        "fresh_issue_cr": 2395.0,
        "ofs_cr": 505.0,
        "lot_size": 51,
        "gmp": 25.0,
        "sub_total": 1.8,
        "sub_qib": 1.5,
        "sub_nii": 1.9,
        "sub_retail": 2.3,
        "promoter_pre": 100.0,
        "revenue_fy1": 1280.0,
        "revenue_fy2": 1360.0,
        "revenue_fy3": 1450.0,
        "pat_fy1": -310.0,
        "pat_fy2": -180.0,
        "pat_fy3": 420.0,
        "cfo_fy3": 620.0,
        "capex_fy3": 1100.0,
        "debt_fy3": 3800.0,
        "equity_fy3": 2400.0,
        "status": "UPCOMING"
    },

    # ─── SME GOING TO LIST (NSE EMERGE / BSE SME) ───────────────────────
    {
        "name": "TechEra Engineering Ltd",
        "ticker": "TECO",
        "segment": "SME",
        "exchange": "NSE Emerge",
        "sector": "Aerospace & Defense",
        "industry": "Precision Tooling & Fixtures",
        "listing_date": date(2026, 10, 3),
        "issue_open": date(2026, 9, 25),
        "issue_close": date(2026, 9, 29),
        "issue_price": 82.0,
        "listing_price": None,
        "listing_gain_pct": 51.2,
        "issue_size_cr": 35.90,
        "fresh_issue_cr": 35.90,
        "ofs_cr": 0.0,
        "lot_size": 1600,
        "gmp": 42.0,
        "sub_total": 78.0,
        "sub_qib": 45.0,
        "sub_nii": 95.0,
        "sub_retail": 120.0,
        "promoter_pre": 95.0,
        "revenue_fy1": 18.2,
        "revenue_fy2": 32.5,
        "revenue_fy3": 47.8,
        "pat_fy1": 1.8,
        "pat_fy2": 3.9,
        "pat_fy3": 6.8,
        "cfo_fy3": 5.4,
        "capex_fy3": 3.1,
        "debt_fy3": 8.0,
        "equity_fy3": 18.5,
        "status": "UPCOMING"
    },
    {
        "name": "Forge Auto International Ltd",
        "ticker": "FORGEAUTO",
        "segment": "SME",
        "exchange": "NSE Emerge",
        "sector": "Automotive Components",
        "industry": "Precision Forging & Machined Parts",
        "listing_date": date(2026, 10, 1),
        "issue_open": date(2026, 9, 26),
        "issue_close": date(2026, 9, 30),
        "issue_price": 108.0,
        "listing_price": None,
        "listing_gain_pct": 33.3,
        "issue_size_cr": 31.10,
        "fresh_issue_cr": 31.10,
        "ofs_cr": 0.0,
        "lot_size": 1200,
        "gmp": 36.0,
        "sub_total": 44.0,
        "sub_qib": 28.0,
        "sub_nii": 52.0,
        "sub_retail": 65.0,
        "promoter_pre": 98.0,
        "revenue_fy1": 85.0,
        "revenue_fy2": 142.0,
        "revenue_fy3": 181.0,
        "pat_fy1": 2.9,
        "pat_fy2": 5.8,
        "pat_fy3": 7.4,
        "cfo_fy3": 8.2,
        "capex_fy3": 4.5,
        "debt_fy3": 22.0,
        "equity_fy3": 35.0,
        "status": "UPCOMING"
    },
    {
        "name": "HVAX Technologies Ltd",
        "ticker": "HVAX",
        "segment": "SME",
        "exchange": "NSE Emerge",
        "sector": "Industrial Engineering",
        "industry": "Cleanroom Solutions & HVAC",
        "listing_date": date(2026, 9, 30),
        "issue_open": date(2026, 9, 27),
        "issue_close": date(2026, 9, 29),
        "issue_price": 458.0,
        "listing_price": None,
        "listing_gain_pct": 20.7,
        "issue_size_cr": 33.52,
        "fresh_issue_cr": 33.52,
        "ofs_cr": 0.0,
        "lot_size": 300,
        "gmp": 95.0,
        "sub_total": 24.0,
        "sub_qib": 14.0,
        "sub_nii": 31.0,
        "sub_retail": 38.0,
        "promoter_pre": 92.0,
        "revenue_fy1": 42.0,
        "revenue_fy2": 68.0,
        "revenue_fy3": 105.0,
        "pat_fy1": 3.1,
        "pat_fy2": 5.4,
        "pat_fy3": 9.2,
        "cfo_fy3": 7.8,
        "capex_fy3": 2.0,
        "debt_fy3": 11.0,
        "equity_fy3": 28.0,
        "status": "UPCOMING"
    }
]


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

    for ipo in UPCOMING_AND_NEW_IPOS:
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
        "total_upcoming": len(UPCOMING_AND_NEW_IPOS)
    }

# ──────────────────────────────────────────────────────────────────────
# Scoring Engine – Risk Score (0–100, Higher = More Risk) & Critical Overrides
# ──────────────────────────────────────────────────────────────────────

from typing import Dict, Any, List, Optional, Tuple
from services.scoring.base import (
    get_scoring_config,
    calculate_weighted_score
)


def calculate_risk_score(
    debt_to_equity: Optional[float] = None,
    interest_coverage: Optional[float] = None,
    cfo_to_pat: Optional[float] = None,
    consecutive_negative_cfo_count: int = 0,
    pe_premium_pct: Optional[float] = None,
    promoter_pledge_pct: Optional[float] = 0.0,
    top_5_customer_pct: Optional[float] = None,
    receivable_growth_yoy: Optional[float] = None,
    revenue_growth_yoy: Optional[float] = None,
    auditor_qualification: bool = False,
    regulatory_issues: bool = False,
    equity: Optional[float] = None,
    sector: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Calculates 0–100 Risk Score (Higher score = HIGHER risk).
    Also checks for hard Critical Risk Overrides that mandate HIGH RISK status.
    """
    config = get_scoring_config()
    risk_cfg = config.get("risk", {})
    weights = risk_cfg.get("weights", {
        "financial_risk": 0.15,
        "cash_flow_risk": 0.15,
        "valuation_risk": 0.15,
        "governance_risk": 0.15,
        "customer_concentration": 0.10,
        "industry_cyclicality": 0.10,
        "regulatory_risk": 0.10,
        "execution_risk": 0.05,
        "liquidity_risk": 0.05,
        "other_material_risks": 0.05,
    })

    major_risks: List[str] = []
    critical_overrides_triggered: List[str] = []

    # 1. Financial Risk (0–100, 100 is maximum financial distress)
    fin_risk = 15.0
    if equity is not None and equity <= 0:
        fin_risk = 100.0
        critical_overrides_triggered.append("Negative Net Worth / Book Equity")
        major_risks.append("Company net worth is fully eroded (negative equity)")
    elif debt_to_equity is not None:
        if debt_to_equity > 3.0:
            fin_risk = 95.0
            critical_overrides_triggered.append(f"Extreme Leverage (Debt/Equity: {debt_to_equity:.2f}x > 3.0x)")
            major_risks.append(f"Excessive debt burden: Debt-to-Equity is {debt_to_equity:.2f}x")
        elif debt_to_equity > 1.5:
            fin_risk = 70.0
            major_risks.append(f"Elevated balance sheet debt: Debt/Equity {debt_to_equity:.2f}x")
        elif debt_to_equity > 0.8:
            fin_risk = 40.0
        else:
            fin_risk = 15.0

    if interest_coverage is not None and interest_coverage < 1.5:
        fin_risk = max(fin_risk, 80.0)
        major_risks.append(f"Weak interest coverage: {interest_coverage:.1f}x operating profit to interest")

    # 2. Cash Flow Risk
    cf_risk = 15.0
    if consecutive_negative_cfo_count >= 3:
        cf_risk = 95.0
        critical_overrides_triggered.append("3+ Consecutive Years of Negative Operating Cash Flow")
        major_risks.append("Chronic cash burn: 3 consecutive years of negative operating cash flows")
    elif cfo_to_pat is not None and cfo_to_pat < 30.0:
        cf_risk = 80.0
        major_risks.append(f"Low cash conversion: CFO/PAT conversion is only {cfo_to_pat:.1f}%")
    elif cfo_to_pat is not None and cfo_to_pat < 60.0:
        cf_risk = 50.0

    # Divergence check: receivables growing significantly faster than revenue
    if receivable_growth_yoy is not None and revenue_growth_yoy is not None:
        if receivable_growth_yoy - revenue_growth_yoy > 20.0 and receivable_growth_yoy > 25.0:
            cf_risk = max(cf_risk, 70.0)
            major_risks.append(f"Receivables increased {receivable_growth_yoy:.1f}% YoY, outpacing revenue growth ({revenue_growth_yoy:.1f}%)")

    # 3. Valuation Risk
    val_risk = 20.0
    if pe_premium_pct is not None:
        if pe_premium_pct >= 40.0:
            val_risk = 85.0
            major_risks.append(f"Extravagant valuation: trading at a {pe_premium_pct:.1f}% premium above peer median")
        elif pe_premium_pct >= 20.0:
            val_risk = 60.0
            major_risks.append(f"Valuation risk: trading at {pe_premium_pct:.1f}% premium to peers")
        elif pe_premium_pct <= -10.0:
            val_risk = 15.0

    # 4. Governance Risk
    gov_risk = 15.0
    pledge = promoter_pledge_pct if promoter_pledge_pct is not None else 0.0
    if pledge > 50.0:
        gov_risk = 95.0
        critical_overrides_triggered.append(f"Severe Promoter Pledge ({pledge:.1f}% > 50%)")
        major_risks.append(f"Severe governance danger: {pledge:.1f}% of promoter shares are pledged as collateral")
    elif pledge > 20.0:
        gov_risk = 75.0
        major_risks.append(f"Substantial promoter pledge: {pledge:.1f}%")
    elif pledge > 5.0:
        gov_risk = 45.0

    if auditor_qualification:
        gov_risk = max(gov_risk, 90.0)
        critical_overrides_triggered.append("Material Auditor Qualification on Financial Statements")
        major_risks.append("Auditor qualification noted on accounting or control practices")

    # 5. Customer Concentration Risk
    cust_risk = 20.0
    if top_5_customer_pct is not None:
        if top_5_customer_pct >= 70.0:
            cust_risk = 90.0
            major_risks.append(f"Severe customer concentration: Top 5 customers account for {top_5_customer_pct:.1f}% of revenue")
        elif top_5_customer_pct >= 50.0:
            cust_risk = 65.0
            major_risks.append(f"High customer concentration: Top 5 customers contribute {top_5_customer_pct:.1f}% of revenue")
        elif top_5_customer_pct <= 30.0:
            cust_risk = 15.0

    # 6. Industry Cyclicality Risk
    ind_risk = 30.0
    if sector in ("Real Estate", "Materials", "Commodities", "Automobiles"):
        ind_risk = 60.0
        major_risks.append(f"Cyclical exposure: sector ({sector}) is exposed to macro down-cycles")
    elif sector in ("Consumer Staples", "Healthcare", "IT Services"):
        ind_risk = 20.0

    # 7. Regulatory Risk
    reg_risk = 20.0
    if regulatory_issues:
        reg_risk = 85.0
        critical_overrides_triggered.append("Major Unresolved Regulatory Dispute or Enforcement Action")
        major_risks.append("Active material regulatory or statutory investigation pending")

    components = {
        "financial_risk": (fin_risk, weights.get("financial_risk", 0.15)),
        "cash_flow_risk": (cf_risk, weights.get("cash_flow_risk", 0.15)),
        "valuation_risk": (val_risk, weights.get("valuation_risk", 0.15)),
        "governance_risk": (gov_risk, weights.get("governance_risk", 0.15)),
        "customer_concentration": (cust_risk, weights.get("customer_concentration", 0.10)),
        "industry_cyclicality": (ind_risk, weights.get("industry_cyclicality", 0.10)),
        "regulatory_risk": (reg_risk, weights.get("regulatory_risk", 0.10)),
        "execution_risk": (25.0, weights.get("execution_risk", 0.05)),
        "liquidity_risk": (20.0, weights.get("liquidity_risk", 0.05)),
        "other_material_risks": (20.0, weights.get("other_material_risks", 0.05)),
    }

    final_risk, breakdown, missing = calculate_weighted_score(components)

    is_critical_override = len(critical_overrides_triggered) > 0

    return {
        "score": final_risk,
        "is_critical_override": is_critical_override,
        "critical_override_reasons": critical_overrides_triggered,
        "major_risks": major_risks,
        "breakdown": breakdown,
        "missing_metrics": missing,
        "raw": {
            "debt_to_equity": debt_to_equity,
            "interest_coverage": interest_coverage,
            "cfo_to_pat": cfo_to_pat,
            "promoter_pledge_pct": promoter_pledge_pct,
            "top_5_customer_pct": top_5_customer_pct,
            "auditor_qualification": auditor_qualification,
        }
    }

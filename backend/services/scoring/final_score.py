# ──────────────────────────────────────────────────────────────────────
# Scoring Engine – Master Final Research Score & Investment Setup Scorer
# ──────────────────────────────────────────────────────────────────────

from typing import Dict, Any, List, Optional
from services.scoring.base import get_scoring_config
from services.scoring.growth import calculate_growth_score
from services.scoring.profitability import calculate_profitability_score
from services.scoring.cashflow import calculate_cash_flow_score
from services.scoring.balance_sheet import calculate_balance_sheet_score
from services.scoring.business_quality import calculate_business_quality_score
from services.scoring.governance import calculate_governance_score
from services.scoring.valuation import calculate_valuation_score
from services.scoring.ipo_quality import calculate_ipo_quality_score
from services.scoring.risk import calculate_risk_score
from services.scoring.confidence import calculate_confidence_score
from services.scoring.explainability import build_explanation_payload
from services.scoring.sector_profiles import get_sector_profile


MODEL_VERSION = "1.0"


def calculate_stability_score(score_history: List[float]) -> float:
    """
    Calculates 0–100 Score Stability Score.
    A company whose score jumps wildly (60 -> 91 -> 65) gets low stability,
    while consistent scores (82 -> 84 -> 85) get high stability.
    """
    if not score_history or len(score_history) < 2:
        return 80.0  # Default neutral/good stability

    mean = sum(score_history) / len(score_history)
    variance = sum((s - mean) ** 2 for s in score_history) / len(score_history)
    std_dev = variance ** 0.5

    # Standard deviation mapping
    if std_dev <= 3.0:
        return 100.0
    elif std_dev <= 6.0:
        return 85.0
    elif std_dev <= 10.0:
        return 70.0
    elif std_dev <= 15.0:
        return 50.0
    else:
        return 30.0


def classify_research_status(
    final_score: float,
    risk_score: float,
    confidence_score: float,
    is_critical_override: bool,
    config: Dict[str, Any]
) -> str:
    """
    Classifies company into:
    - HIGH RISK (hard override)
    - INSUFFICIENT DATA (< 40 confidence)
    - STRONG RESEARCH CANDIDATE
    - RESEARCH CANDIDATE
    - WATCH
    - NEUTRAL
    """
    if is_critical_override:
        return "HIGH RISK"

    if confidence_score < 40.0:
        return "INSUFFICIENT DATA"

    rules = config.get("status_rules", {})
    strong_cfg = rules.get("strong_research_candidate", {"min_final_score": 85.0, "max_risk": 25.0, "min_confidence": 70.0})
    cand_cfg = rules.get("research_candidate", {"min_final_score": 75.0, "max_risk": 40.0, "min_confidence": 55.0})
    watch_cfg = rules.get("watch", {"min_final_score": 65.0})

    if (
        final_score >= strong_cfg.get("min_final_score", 85.0)
        and risk_score <= strong_cfg.get("max_risk", 25.0)
        and confidence_score >= strong_cfg.get("min_confidence", 70.0)
    ):
        return "STRONG RESEARCH CANDIDATE"

    if (
        final_score >= cand_cfg.get("min_final_score", 75.0)
        and risk_score <= cand_cfg.get("max_risk", 40.0)
        and confidence_score >= cand_cfg.get("min_confidence", 55.0)
    ):
        return "RESEARCH CANDIDATE"

    if final_score >= watch_cfg.get("min_final_score", 65.0):
        return "WATCH"

    return "NEUTRAL"


def compute_all_ipo_scores(
    # Company identification
    sector: Optional[str] = None,
    # Growth metrics
    revenue_cagr_3y: Optional[float] = None,
    pat_cagr_3y: Optional[float] = None,
    eps_cagr_3y: Optional[float] = None,
    latest_rev_yoy: Optional[float] = None,
    latest_pat_yoy: Optional[float] = None,
    revenue_growth_history: Optional[List[Optional[float]]] = None,
    pat_growth_history: Optional[List[Optional[float]]] = None,
    revenue_cagr_5y: Optional[float] = None,
    pat_cagr_5y: Optional[float] = None,
    # Profitability metrics
    roce: Optional[float] = None,
    roe: Optional[float] = None,
    ebitda_margin: Optional[float] = None,
    pat_margin: Optional[float] = None,
    gross_margin: Optional[float] = None,
    margin_history: Optional[List[Optional[float]]] = None,
    # Cash Flow metrics
    cfo_to_pat_avg: Optional[float] = None,
    fcf_history: Optional[List[Optional[float]]] = None,
    cfo_history: Optional[List[Optional[float]]] = None,
    pat_history: Optional[List[Optional[float]]] = None,
    latest_cfo: Optional[float] = None,
    latest_pat: Optional[float] = None,
    latest_fcf: Optional[float] = None,
    receivable_days: Optional[float] = None,
    inventory_days: Optional[float] = None,
    cash_conversion_cycle: Optional[float] = None,
    capex_to_revenue: Optional[float] = None,
    # Balance Sheet metrics
    debt_to_equity: Optional[float] = None,
    net_debt_to_ebitda: Optional[float] = None,
    interest_coverage: Optional[float] = None,
    current_ratio: Optional[float] = None,
    debt_history: Optional[List[Optional[float]]] = None,
    equity: Optional[float] = None,
    ebitda: Optional[float] = None,
    # Business Quality & Moat
    top_5_customer_pct: Optional[float] = None,
    business_model_evidence: Optional[Dict[str, Any]] = None,
    moat_factors: Optional[Dict[str, float]] = None,
    # Governance metrics
    promoter_holding: Optional[float] = None,
    promoter_pledge_pct: Optional[float] = 0.0,
    promoter_holding_change: Optional[float] = None,
    related_party_tx_pct_revenue: Optional[float] = None,
    auditor_qualification: bool = False,
    auditor_resignation: bool = False,
    governance_flags: Optional[Dict[str, Any]] = None,
    # Valuation metrics
    pe_ratio: Optional[float] = None,
    ev_ebitda: Optional[float] = None,
    price_to_book: Optional[float] = None,
    price_to_sales: Optional[float] = None,
    peer_median_pe: Optional[float] = None,
    peer_median_ev_ebitda: Optional[float] = None,
    peer_median_pb: Optional[float] = None,
    historical_median_pe: Optional[float] = None,
    historical_percentile: Optional[float] = None,
    # IPO Details
    fresh_issue_cr: Optional[float] = None,
    ofs_cr: Optional[float] = None,
    issue_size_cr: Optional[float] = None,
    issue_price: Optional[float] = None,
    listing_price: Optional[float] = None,
    use_of_proceeds: Optional[str] = None,
    subscription_qib: Optional[float] = None,
    years_track_record: Optional[int] = 3,
    ipo_pe: Optional[float] = None,
    # Score History
    previous_scores: Optional[List[float]] = None,
) -> Dict[str, Any]:
    """
    Master scoring pipeline. Executes all independent scorers, combines them
    according to YAML weights, enforces critical risk overrides, and produces
    complete explainable output.
    """
    config = get_scoring_config()
    profile = get_sector_profile(sector)

    # 1. Growth Score
    growth_res = calculate_growth_score(
        revenue_cagr_3y=revenue_cagr_3y,
        pat_cagr_3y=pat_cagr_3y,
        eps_cagr_3y=eps_cagr_3y,
        latest_rev_yoy=latest_rev_yoy,
        latest_pat_yoy=latest_pat_yoy,
        revenue_growth_history=revenue_growth_history or [],
        pat_growth_history=pat_growth_history or [],
        revenue_cagr_5y=revenue_cagr_5y,
        pat_cagr_5y=pat_cagr_5y,
    )
    growth_score = growth_res["score"] or 50.0

    # 2. Profitability Score
    prof_res = calculate_profitability_score(
        roce=roce,
        roe=roe,
        ebitda_margin=ebitda_margin,
        pat_margin=pat_margin,
        margin_history=margin_history or [],
        debt_to_equity=debt_to_equity,
        equity=equity,
    )
    profitability_score = prof_res["score"] or 50.0

    # 3. Cash Flow Score
    cf_res = calculate_cash_flow_score(
        cfo_to_pat_avg=cfo_to_pat_avg,
        fcf_history=fcf_history or [],
        cfo_history=cfo_history or [],
        pat_history=pat_history or [],
        latest_cfo=latest_cfo,
        latest_pat=latest_pat,
        latest_fcf=latest_fcf,
        receivable_days=receivable_days,
        inventory_days=inventory_days,
        cash_conversion_cycle=cash_conversion_cycle,
        revenue_growth_yoy=latest_rev_yoy,
        capex_to_revenue=capex_to_revenue,
    )
    cash_flow_score = cf_res["score"] or 50.0

    # 4. Balance Sheet Score
    bs_res = calculate_balance_sheet_score(
        debt_to_equity=debt_to_equity,
        net_debt_to_ebitda=net_debt_to_ebitda,
        interest_coverage=interest_coverage,
        current_ratio=current_ratio,
        debt_history=debt_history or [],
        equity=equity,
        is_financial_sector=profile.is_financial,
    )
    balance_sheet_score = bs_res["score"] or 50.0

    # ── FUNDAMENTAL QUALITY SCORE ──
    # Fundamental Score = Growth * 0.30 + Profitability * 0.30 + CashFlow * 0.20 + BalanceSheet * 0.20
    fund_weights = config.get("fundamental_weights", {
        "growth": 0.30,
        "profitability": 0.30,
        "cash_flow": 0.20,
        "balance_sheet": 0.20,
    })
    fundamental_quality_score = round(
        growth_score * fund_weights.get("growth", 0.30)
        + profitability_score * fund_weights.get("profitability", 0.30)
        + cash_flow_score * fund_weights.get("cash_flow", 0.20)
        + balance_sheet_score * fund_weights.get("balance_sheet", 0.20),
        2
    )

    # 5. Business Quality Score & Moat
    bq_res = calculate_business_quality_score(
        top_5_customer_pct=top_5_customer_pct,
        gross_margin=gross_margin,
        roce=roce,
        revenue_cagr_3y=revenue_cagr_3y,
        business_model_evidence=business_model_evidence,
        moat_factors=moat_factors,
        sector=sector,
    )
    business_quality_score = bq_res["score"] or 60.0
    moat_score = bq_res["moat_score"]

    # 6. Governance Score
    gov_res = calculate_governance_score(
        promoter_holding=promoter_holding,
        promoter_pledge_pct=promoter_pledge_pct,
        promoter_holding_change=promoter_holding_change,
        related_party_tx_pct_revenue=related_party_tx_pct_revenue,
        auditor_qualification=auditor_qualification,
        auditor_resignation=auditor_resignation,
        governance_flags=governance_flags,
    )
    governance_score = gov_res["score"] or 70.0

    # 7. Valuation Score
    val_res = calculate_valuation_score(
        pe_ratio=pe_ratio,
        ev_ebitda=ev_ebitda,
        price_to_book=price_to_book,
        peer_median_pe=peer_median_pe,
        peer_median_ev_ebitda=peer_median_ev_ebitda,
        peer_median_pb=peer_median_pb,
        historical_median_pe=historical_median_pe,
        historical_percentile=historical_percentile,
        eps_growth_historical=eps_cagr_3y,
        price_to_sales=price_to_sales,
        pat=latest_pat,
        ebitda=ebitda,
        sector=sector,
    )
    valuation_score = val_res["score"] or 50.0

    # 8. IPO Quality Score
    ipo_res = calculate_ipo_quality_score(
        fresh_issue_cr=fresh_issue_cr,
        ofs_cr=ofs_cr,
        issue_size_cr=issue_size_cr,
        issue_price=issue_price,
        listing_price=listing_price,
        use_of_proceeds=use_of_proceeds,
        subscription_qib=subscription_qib,
        years_track_record=years_track_record,
        ipo_pe=ipo_pe,
        peer_pe=peer_median_pe,
    )
    ipo_quality_score = ipo_res["score"] or 60.0

    # 9. Risk Score & Critical Overrides
    consecutive_neg_cfo = 0
    if cfo_history:
        for c in reversed(cfo_history):
            if c is not None and c < 0:
                consecutive_neg_cfo += 1
            else:
                break

    rec_growth_yoy = None
    if receivable_days is not None and latest_rev_yoy is not None:
        rec_growth_yoy = latest_rev_yoy  # baseline approximation

    risk_res = calculate_risk_score(
        debt_to_equity=debt_to_equity,
        interest_coverage=interest_coverage,
        cfo_to_pat=cfo_to_pat_avg,
        consecutive_negative_cfo_count=consecutive_neg_cfo,
        pe_premium_pct=val_res.get("pe_premium_pct"),
        promoter_pledge_pct=promoter_pledge_pct,
        top_5_customer_pct=top_5_customer_pct,
        receivable_growth_yoy=rec_growth_yoy,
        revenue_growth_yoy=latest_rev_yoy,
        auditor_qualification=auditor_qualification,
        regulatory_issues=governance_flags.get("regulatory_investigation", False) if governance_flags else False,
        equity=equity,
        sector=sector,
    )
    risk_score = risk_res["score"] or 30.0
    is_critical_override = risk_res["is_critical_override"]
    critical_reasons = risk_res["critical_override_reasons"]

    # 10. Confidence Score
    confidence_res = calculate_confidence_score(
        years_financial_history=years_track_record if years_track_record is not None else 3,
        has_5y_history=revenue_cagr_5y is not None,
        is_audited=not auditor_qualification if years_track_record != 0 else False,
        has_cash_flow_history=len(cfo_history or []) >= 2,
        has_shareholding_history=promoter_holding is not None,
        has_peer_data=peer_median_pe is not None,
        post_listing_quarters_count=4 if years_track_record != 0 else 0,
    )
    confidence_score = confidence_res["score"] or 60.0

    # ── FINAL RESEARCH SCORE ──
    # final_score = (
    #     fundamental_score * 0.50
    #     + business_quality_score * 0.15
    #     + governance_score * 0.10
    #     + valuation_score * 0.15
    #     + ipo_quality_score * 0.10
    # )
    final_weights = config.get("final_score_weights", {
        "fundamental_quality": 0.50,
        "business_quality": 0.15,
        "governance": 0.10,
        "valuation": 0.15,
        "ipo_quality": 0.10,
    })
    final_research_score = round(
        fundamental_quality_score * final_weights.get("fundamental_quality", 0.50)
        + business_quality_score * final_weights.get("business_quality", 0.15)
        + governance_score * final_weights.get("governance", 0.10)
        + valuation_score * final_weights.get("valuation", 0.15)
        + ipo_quality_score * final_weights.get("ipo_quality", 0.10),
        2
    )

    # ── INVESTMENT SETUP SCORE ──
    # investment_setup = (
    #     fundamental_score * 0.35
    #     + business_quality_score * 0.20
    #     + valuation_score * 0.25
    #     + governance_score * 0.10
    #     + (100 - risk_score) * 0.10
    # )
    setup_weights = config.get("investment_setup_weights", {
        "fundamental_quality": 0.35,
        "business_quality": 0.20,
        "valuation": 0.25,
        "governance": 0.10,
        "risk_quality": 0.10,
    })
    risk_quality = max(0.0, 100.0 - risk_score)
    investment_setup_score = round(
        fundamental_quality_score * setup_weights.get("fundamental_quality", 0.35)
        + business_quality_score * setup_weights.get("business_quality", 0.20)
        + valuation_score * setup_weights.get("valuation", 0.25)
        + governance_score * setup_weights.get("governance", 0.10)
        + risk_quality * setup_weights.get("risk_quality", 0.10),
        2
    )

    # ── RESEARCH STATUS ──
    research_status = classify_research_status(
        final_research_score,
        risk_score,
        confidence_score,
        is_critical_override,
        config
    )

    # Stability score
    stability_score = calculate_stability_score(previous_scores or [final_research_score])

    # Aggregate explanations
    all_positives = (
        growth_res.get("positive_factors", [])
        + prof_res.get("positive_factors", [])
        + cf_res.get("positive_factors", [])
        + bs_res.get("positive_factors", [])
        + bq_res.get("positive_factors", [])
        + gov_res.get("positive_factors", [])
        + val_res.get("positive_factors", [])
        + ipo_res.get("positive_factors", [])
    )
    all_negatives = (
        growth_res.get("negative_factors", [])
        + prof_res.get("negative_factors", [])
        + cf_res.get("negative_factors", [])
        + bs_res.get("negative_factors", [])
        + bq_res.get("negative_factors", [])
        + gov_res.get("negative_factors", [])
        + val_res.get("negative_factors", [])
        + ipo_res.get("negative_factors", [])
    )
    all_warnings = (
        growth_res.get("warnings", [])
        + prof_res.get("warnings", [])
        + cf_res.get("warnings", [])
        + bs_res.get("warnings", [])
        + bq_res.get("warnings", [])
        + gov_res.get("warnings", [])
        + val_res.get("warnings", [])
        + ipo_res.get("warnings", [])
    )

    override_msg = None
    if is_critical_override:
        override_msg = f"OVERRIDDEN TO HIGH RISK: {', '.join(critical_reasons)}"
        all_warnings.insert(0, override_msg)

    scores_dict = {
        "final_research_score": final_research_score,
        "fundamental_quality_score": fundamental_quality_score,
        "growth_score": round(growth_score, 1),
        "profitability_score": round(profitability_score, 1),
        "cash_flow_score": round(cash_flow_score, 1),
        "balance_sheet_score": round(balance_sheet_score, 1),
        "business_quality_score": round(business_quality_score, 1),
        "moat_score": round(moat_score, 1),
        "governance_score": round(governance_score, 1),
        "valuation_score": round(valuation_score, 1),
        "ipo_quality_score": round(ipo_quality_score, 1),
        "risk_score": round(risk_score, 1),
        "confidence_score": round(confidence_score, 1),
        "investment_setup_score": investment_setup_score,
        "stability_score": stability_score,
    }

    explanation_payload = build_explanation_payload(
        final_score=final_research_score,
        status=research_status,
        scores_dict=scores_dict,
        positives=all_positives,
        negatives=all_negatives,
        warnings=all_warnings,
        major_risks=risk_res.get("major_risks", []),
        is_critical_override=is_critical_override,
        override_reason=override_msg,
    )

    return {
        "scoring_model_version": MODEL_VERSION,
        "scores": scores_dict,
        "research_status": research_status,
        "is_critical_override": is_critical_override,
        "override_reason": override_msg,
        "explanations": explanation_payload,
        "details": {
            "growth": growth_res,
            "profitability": prof_res,
            "cash_flow": cf_res,
            "balance_sheet": bs_res,
            "business_quality": bq_res,
            "governance": gov_res,
            "valuation": val_res,
            "ipo_quality": ipo_res,
            "risk": risk_res,
            "confidence": confidence_res,
        }
    }

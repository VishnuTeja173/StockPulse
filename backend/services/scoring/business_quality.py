# ──────────────────────────────────────────────────────────────────────
# Scoring Engine – Business Quality & Moat Score (0–100)
# ──────────────────────────────────────────────────────────────────────

from typing import Dict, Any, List, Optional
from services.scoring.base import (
    get_scoring_config,
    normalize_ascending_bands,
    calculate_weighted_score
)


def calculate_moat_score(
    moat_factors: Optional[Dict[str, float]] = None,
    qualitative_evidence: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    Calculates 0–100 Moat Assessment Score based on structured evidence.
    Factors: entry barriers, switching costs, brand, tech, distribution, cost advantage, network effects.
    """
    factors = moat_factors or {}
    evidence = qualitative_evidence or {}

    config = get_scoring_config()
    bq_cfg = config.get("business_quality", {})
    weights = bq_cfg.get("moat_factors", {
        "entry_barriers": 0.15,
        "switching_costs": 0.15,
        "brand_strength": 0.15,
        "technology_ip": 0.15,
        "distribution_network": 0.10,
        "cost_advantage": 0.10,
        "network_effects": 0.10,
        "regulatory_licenses": 0.10,
    })

    components = {}
    for factor_name, weight in weights.items():
        score = factors.get(factor_name)
        # Check if qualitative evidence exists
        if score is None and factor_name in evidence:
            score = 75.0 if evidence[factor_name] else 40.0
        components[factor_name] = (score, weight)

    score, breakdown, missing = calculate_weighted_score(components)
    confidence = "Medium" if len(missing) <= 3 else "Low"

    return {
        "score": score or 60.0,
        "breakdown": breakdown,
        "confidence": confidence,
        "missing_factors": missing,
    }


def calculate_business_quality_score(
    top_5_customer_pct: Optional[float] = None,
    gross_margin: Optional[float] = None,
    roce: Optional[float] = None,
    revenue_cagr_3y: Optional[float] = None,
    business_model_evidence: Optional[Dict[str, Any]] = None,
    moat_factors: Optional[Dict[str, float]] = None,
    sector: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Calculates 0–100 Business Quality Score based on structured evidence:
    Scalability, industry structure, moat, customer concentration, pricing power,
    capital efficiency, cyclicality, and execution.
    """
    config = get_scoring_config()
    bq_cfg = config.get("business_quality", {})
    weights = bq_cfg.get("weights", {
        "scalability": 0.20,
        "industry_structure": 0.15,
        "moat": 0.20,
        "customer_diversification": 0.10,
        "pricing_power": 0.10,
        "capital_efficiency": 0.10,
        "cyclicality_resilience": 0.10,
        "management_execution": 0.05,
    })

    positives = []
    negatives = []
    warnings = []
    evidence = business_model_evidence or {}

    # 1. Scalability (Operating leverage + revenue CAGR)
    scalability_score = None
    if revenue_cagr_3y is not None:
        if revenue_cagr_3y >= 25:
            scalability_score = 90.0
        elif revenue_cagr_3y >= 15:
            scalability_score = 75.0
        elif revenue_cagr_3y >= 8:
            scalability_score = 60.0
        else:
            scalability_score = 40.0
    if evidence.get("scalable_business_model"):
        scalability_score = min(100.0, (scalability_score or 65.0) + 10.0)

    # 2. Industry structure
    industry_score = 70.0
    if evidence.get("consolidated_market"):
        industry_score = 85.0
        positives.append("Operates in an organized, consolidating industry with high entry barriers")
    elif evidence.get("fragmented_unorganized"):
        industry_score = 50.0

    # 3. Competitive Advantage / Moat
    moat_result = calculate_moat_score(moat_factors, evidence)
    moat_score = moat_result["score"]
    if moat_score >= 75:
        positives.append(f"Identifiable competitive moat: {moat_score:.0f}/100 ({moat_result['confidence']} confidence)")

    # 4. Customer Diversification (Top 5 customer %)
    cust_score = None
    if top_5_customer_pct is not None:
        cust_score = normalize_ascending_bands(
            top_5_customer_pct,
            bq_cfg.get("customer_concentration_bands", [
                [30.0, 95], [50.0, 75], [70.0, 50], [100.0, 25]
            ])
        )
        if top_5_customer_pct > 60:
            warnings.append(f"Elevated customer concentration: Top 5 customers account for {top_5_customer_pct:.1f}% of revenue")
        elif top_5_customer_pct < 35:
            positives.append(f"Well-diversified customer base (Top 5: {top_5_customer_pct:.1f}%)")

    # 5. Pricing power (reflected in Gross Margin stability/level)
    pricing_power_score = None
    if gross_margin is not None:
        if gross_margin >= 50:
            pricing_power_score = 95.0
            positives.append(f"Strong gross margin pricing power: {gross_margin:.1f}%")
        elif gross_margin >= 35:
            pricing_power_score = 80.0
        elif gross_margin >= 20:
            pricing_power_score = 60.0
        else:
            pricing_power_score = 35.0

    # 6. Capital efficiency (ROCE level)
    capital_eff_score = None
    if roce is not None:
        if roce >= 25:
            capital_eff_score = 100.0
        elif roce >= 18:
            capital_eff_score = 85.0
        elif roce >= 12:
            capital_eff_score = 65.0
        else:
            capital_eff_score = 35.0

    # 7. Cyclicality & Resilience
    cyclicality_score = 75.0
    if sector in ("Consumer Staples", "Healthcare", "Technology"):
        cyclicality_score = 85.0
    elif sector in ("Real Estate", "Materials", "Automobiles"):
        cyclicality_score = 55.0
        negatives.append("Subject to economic and sector cyclicality")

    # 8. Management execution
    exec_score = 75.0
    if evidence.get("track_record_expansion"):
        exec_score = 85.0

    components = {
        "scalability": (scalability_score, weights.get("scalability", 0.20)),
        "industry_structure": (industry_score, weights.get("industry_structure", 0.15)),
        "moat": (moat_score, weights.get("moat", 0.20)),
        "customer_diversification": (cust_score, weights.get("customer_diversification", 0.10)),
        "pricing_power": (pricing_power_score, weights.get("pricing_power", 0.10)),
        "capital_efficiency": (capital_eff_score, weights.get("capital_efficiency", 0.10)),
        "cyclicality_resilience": (cyclicality_score, weights.get("cyclicality_resilience", 0.10)),
        "management_execution": (exec_score, weights.get("management_execution", 0.05)),
    }

    final_score, breakdown, missing = calculate_weighted_score(components)

    return {
        "score": final_score,
        "moat_score": moat_score,
        "moat_details": moat_result,
        "breakdown": breakdown,
        "missing_metrics": missing,
        "positive_factors": positives,
        "negative_factors": negatives,
        "warnings": warnings,
        "raw": {
            "top_5_customer_pct": top_5_customer_pct,
            "gross_margin": gross_margin,
            "roce": roce,
            "sector": sector,
        }
    }

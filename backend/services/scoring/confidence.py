# ──────────────────────────────────────────────────────────────────────
# Scoring Engine – Confidence Score (0–100, Higher = More Confidence)
# ──────────────────────────────────────────────────────────────────────

from typing import Dict, Any, List, Optional
from services.scoring.base import (
    get_scoring_config,
    calculate_weighted_score
)


def calculate_confidence_score(
    years_financial_history: int = 3,
    has_5y_history: bool = False,
    is_audited: bool = True,
    has_cash_flow_history: bool = True,
    has_shareholding_history: bool = True,
    has_peer_data: bool = True,
    post_listing_quarters_count: int = 0,
    source_quality_tier: str = "high",  # "high", "medium", "low"
) -> Dict[str, Any]:
    """
    Calculates 0–100 Data Confidence Score.
    Measures depth and reliability of available disclosures.
    """
    config = get_scoring_config()
    conf_cfg = config.get("confidence", {})
    weights = conf_cfg.get("weights", {
        "five_year_history": 0.20,
        "three_year_history": 0.15,
        "audited_financials": 0.15,
        "cash_flow_history": 0.15,
        "shareholding_governance": 0.10,
        "peer_comparison_availability": 0.10,
        "post_listing_history": 0.10,
        "source_quality": 0.05,
    })

    # 1. 5-year history
    s_5y = 100.0 if has_5y_history or years_financial_history >= 5 else 25.0

    # 2. 3-year history
    s_3y = 100.0 if years_financial_history >= 3 else (years_financial_history / 3.0) * 100.0

    # 3. Audited financials
    s_audited = 100.0 if is_audited else 40.0

    # 4. Cash flow history
    s_cf = 100.0 if has_cash_flow_history else 20.0

    # 5. Shareholding / governance history
    s_sh = 90.0 if has_shareholding_history else 30.0

    # 6. Peer comparison availability
    s_peer = 90.0 if has_peer_data else 35.0

    # 7. Post-listing history (seasoning)
    if post_listing_quarters_count >= 8:
        s_post = 100.0
    elif post_listing_quarters_count >= 4:
        s_post = 80.0
    elif post_listing_quarters_count >= 1:
        s_post = 60.0
    else:
        s_post = 35.0  # Freshly listed IPO

    # 8. Source quality
    s_source = 100.0 if source_quality_tier == "high" else 70.0 if source_quality_tier == "medium" else 40.0

    components = {
        "five_year_history": (s_5y, weights.get("five_year_history", 0.20)),
        "three_year_history": (s_3y, weights.get("three_year_history", 0.15)),
        "audited_financials": (s_audited, weights.get("audited_financials", 0.15)),
        "cash_flow_history": (s_cf, weights.get("cash_flow_history", 0.15)),
        "shareholding_governance": (s_sh, weights.get("shareholding_governance", 0.10)),
        "peer_comparison_availability": (s_peer, weights.get("peer_comparison_availability", 0.10)),
        "post_listing_history": (s_post, weights.get("post_listing_history", 0.10)),
        "source_quality": (s_source, weights.get("source_quality", 0.05)),
    }

    final_conf, breakdown, missing = calculate_weighted_score(components)

    is_insufficient_data = (final_conf or 0.0) < 40.0

    return {
        "score": final_conf,
        "is_insufficient_data": is_insufficient_data,
        "breakdown": breakdown,
        "missing_metrics": missing,
        "raw": {
            "years_financial_history": years_financial_history,
            "has_5y_history": has_5y_history,
            "post_listing_quarters": post_listing_quarters_count,
            "has_peer_data": has_peer_data,
        }
    }

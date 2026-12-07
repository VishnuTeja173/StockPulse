# ──────────────────────────────────────────────────────────────────────
# Scoring Engine – Governance Score (0–100)
# ──────────────────────────────────────────────────────────────────────

from typing import Dict, Any, List, Optional
from services.scoring.base import (
    get_scoring_config,
    calculate_weighted_score
)


def calculate_governance_score(
    promoter_holding: Optional[float] = None,
    promoter_pledge_pct: Optional[float] = 0.0,
    promoter_holding_change: Optional[float] = None,
    related_party_tx_pct_revenue: Optional[float] = None,
    auditor_qualification: bool = False,
    auditor_resignation: bool = False,
    management_turnover_flag: bool = False,
    capital_allocation_rating: Optional[float] = None,
    governance_flags: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    Calculates 0–100 Governance Score.
    Applies heavy penalties for promoter pledging, related-party transactions,
    and auditor qualifications/resignations.
    """
    config = get_scoring_config()
    gov_cfg = config.get("governance", {})
    weights = gov_cfg.get("weights", {
        "promoter_holding_stability": 0.20,
        "promoter_pledge": 0.20,
        "related_party_transactions": 0.20,
        "auditor_history": 0.15,
        "management_changes": 0.10,
        "capital_allocation": 0.10,
        "other_events": 0.05,
    })

    positives = []
    negatives = []
    warnings = []
    flags = governance_flags or {}

    # 1. Promoter Holding & Stability
    promoter_score = None
    if promoter_holding is not None:
        if promoter_holding >= 60:
            promoter_score = 95.0
            positives.append(f"Significant promoter alignment: {promoter_holding:.1f}% holding")
        elif promoter_holding >= 50:
            promoter_score = 85.0
        elif promoter_holding >= 35:
            promoter_score = 70.0
        elif promoter_holding >= 20:
            promoter_score = 50.0
        else:
            promoter_score = 35.0
            warnings.append(f"Low promoter stake: {promoter_holding:.1f}%")

        if promoter_holding_change is not None and promoter_holding_change < -5.0:
            promoter_score = max(20.0, promoter_score - 20.0)
            warnings.append(f"Promoter stake diluted by {abs(promoter_holding_change):.1f}% recently")

    # 2. Promoter Pledge
    pledge_val = promoter_pledge_pct if promoter_pledge_pct is not None else 0.0
    pledge_score = 100.0
    is_severe_pledge = False

    if pledge_val == 0.0:
        pledge_score = 100.0
        positives.append("Clean shareholding structure: 0% promoter pledge")
    elif pledge_val <= 5.0:
        pledge_score = 85.0
        warnings.append(f"Minor promoter pledge: {pledge_val:.1f}%")
    elif pledge_val <= 10.0:
        pledge_score = 65.0
        warnings.append(f"Moderate promoter pledge: {pledge_val:.1f}%")
    elif pledge_val <= 25.0:
        pledge_score = 40.0
        warnings.append(f"Significant promoter pledge: {pledge_val:.1f}%")
        negatives.append("Elevated promoter share pledge")
    else:
        pledge_score = 10.0
        is_severe_pledge = True
        warnings.append(f"Severe promoter pledge: {pledge_val:.1f}% of promoter holding pledged!")
        negatives.append("Critical risk: Substantial promoter pledge")

    # 3. Related Party Transactions (% of Revenue)
    rpt_score = 90.0
    if related_party_tx_pct_revenue is not None:
        if related_party_tx_pct_revenue <= 2.0:
            rpt_score = 95.0
            positives.append("Negligible related-party transactions (<2% of revenue)")
        elif related_party_tx_pct_revenue <= 5.0:
            rpt_score = 80.0
        elif related_party_tx_pct_revenue <= 10.0:
            rpt_score = 55.0
            warnings.append(f"Noticeable related-party transactions: {related_party_tx_pct_revenue:.1f}% of revenue")
        else:
            rpt_score = 25.0
            negatives.append(f"High related-party transactions: {related_party_tx_pct_revenue:.1f}% of revenue")

    # 4. Auditor History
    auditor_score = 95.0
    if auditor_qualification:
        auditor_score -= 50.0
        warnings.append("Material auditor qualification present in audit report")
        negatives.append("Auditor qualification on financial statements")
    if auditor_resignation:
        auditor_score -= 40.0
        warnings.append("Auditor resignation/abrupt change noted")
        negatives.append("Historical auditor resignation")

    # 5. Management Changes
    management_score = 85.0
    if management_turnover_flag or flags.get("frequent_ceo_cfo_turnover"):
        management_score = 40.0
        warnings.append("High executive turnover observed in key management personnel")

    # 6. Capital Allocation
    cap_alloc_score = capital_allocation_rating or 80.0

    # 7. Other governance events
    other_score = 85.0
    if flags.get("sebi_enquiry") or flags.get("regulatory_investigation"):
        other_score = 20.0
        warnings.append("Active regulatory scrutiny or SEBI inquiry reported")

    components = {
        "promoter_holding_stability": (promoter_score, weights.get("promoter_holding_stability", 0.20)),
        "promoter_pledge": (pledge_score, weights.get("promoter_pledge", 0.20)),
        "related_party_transactions": (rpt_score, weights.get("related_party_transactions", 0.20)),
        "auditor_history": (auditor_score, weights.get("auditor_history", 0.15)),
        "management_changes": (management_score, weights.get("management_changes", 0.10)),
        "capital_allocation": (cap_alloc_score, weights.get("capital_allocation", 0.10)),
        "other_events": (other_score, weights.get("other_events", 0.05)),
    }

    final_score, breakdown, missing = calculate_weighted_score(components)

    return {
        "score": final_score,
        "breakdown": breakdown,
        "missing_metrics": missing,
        "positive_factors": positives,
        "negative_factors": negatives,
        "warnings": warnings,
        "is_severe_pledge": is_severe_pledge,
        "raw": {
            "promoter_holding": promoter_holding,
            "promoter_pledge_pct": pledge_val,
            "related_party_tx_pct_revenue": related_party_tx_pct_revenue,
            "auditor_qualification": auditor_qualification,
        }
    }

# ──────────────────────────────────────────────────────────────────────
# Scoring Engine – IPO Quality Score (0–100)
# ──────────────────────────────────────────────────────────────────────

from typing import Dict, Any, List, Optional
from services.scoring.base import (
    get_scoring_config,
    normalize_descending_bands,
    normalize_ascending_bands,
    calculate_weighted_score
)


def calculate_ipo_quality_score(
    fresh_issue_cr: Optional[float] = None,
    ofs_cr: Optional[float] = None,
    issue_size_cr: Optional[float] = None,
    issue_price: Optional[float] = None,
    listing_price: Optional[float] = None,
    use_of_proceeds: Optional[str] = None,
    subscription_qib: Optional[float] = None,
    years_track_record: Optional[int] = 3,
    ipo_pe: Optional[float] = None,
    peer_pe: Optional[float] = None,
) -> Dict[str, Any]:
    """
    Calculates 0–100 IPO Quality Score.
    Evaluates IPO valuation reasonableness, capital deployment (fresh issue vs OFS exit),
    use of proceeds, and institutional backing.
    Subscription total is not used to inflate fundamentals.
    """
    config = get_scoring_config()
    ipo_cfg = config.get("ipo_quality", {})
    weights = ipo_cfg.get("weights", {
        "ipo_valuation": 0.25,
        "fresh_issue_purpose": 0.20,
        "ofs_promoter_selling": 0.15,
        "use_of_proceeds": 0.15,
        "financial_track_record": 0.10,
        "issue_structure": 0.05,
        "anchor_institutional": 0.05,
        "ipo_specific_risks": 0.05,
    })

    positives = []
    negatives = []
    warnings = []

    # 1. IPO Valuation at Issue Price vs Peers
    ipo_val_score = 70.0
    if ipo_pe is not None and peer_pe is not None and peer_pe > 0:
        ipo_diff = ((ipo_pe - peer_pe) / peer_pe) * 100
        ipo_val_score = normalize_ascending_bands(
            ipo_diff, [
                [-20.0, 100], [-10.0, 90], [0.0, 80], [15.0, 60], [30.0, 40], [9999.0, 20]
            ]
        )
        if ipo_diff <= -10:
            positives.append(f"Reasonable IPO pricing: Issue price P/E ({ipo_pe:.1f}x) discounted vs peers ({peer_pe:.1f}x)")
        elif ipo_diff > 25:
            negatives.append(f"Aggressive IPO pricing: Issue price P/E was {ipo_diff:.1f}% above peer median")

    # 2. Fresh Issue vs OFS Purpose
    fresh_ratio = None
    fresh_score = None
    ofs_score = None

    if fresh_issue_cr is not None and issue_size_cr is not None and issue_size_cr > 0:
        fresh_ratio = (fresh_issue_cr / issue_size_cr) * 100
        fresh_score = normalize_descending_bands(
            fresh_ratio, ipo_cfg.get("fresh_issue_ratio_bands", [
                [80.0, 100], [60.0, 85], [40.0, 70], [20.0, 45], [0.0, 20]
            ])
        )
        ofs_ratio = 100.0 - fresh_ratio
        if fresh_ratio >= 70:
            positives.append(f"High Fresh Issue component ({fresh_ratio:.0f}% of proceeds goes directly to fund business expansion)")
        elif fresh_ratio <= 20:
            negatives.append(f"Predominantly Offer For Sale (OFS): {ofs_ratio:.0f}% of proceeds goes to selling shareholders")
            warnings.append("High OFS proportion: limited fresh capital injected into company")

        # OFS score: lower OFS is better
        ofs_score = 100.0 - (ofs_ratio * 0.8)

    # 3. Use of Proceeds
    proceeds_score = 75.0
    if use_of_proceeds:
        if isinstance(use_of_proceeds, dict):
            # Dict of categories and amounts/percentages e.g. {"capex": 30, "debt_repayment": 40}
            capex_alloc = use_of_proceeds.get("capex", 0) + use_of_proceeds.get("expansion", 0) + use_of_proceeds.get("growth", 0)
            debt_alloc = use_of_proceeds.get("debt_repayment", 0) + use_of_proceeds.get("debt", 0)
            if capex_alloc > 40:
                proceeds_score = 95.0
                positives.append("IPO proceeds allocated predominantly to capacity expansion and growth capex")
            elif debt_alloc > 40:
                proceeds_score = 85.0
                positives.append("IPO proceeds utilized significantly for balance sheet debt reduction")
            elif capex_alloc + debt_alloc > 50:
                proceeds_score = 80.0
        elif isinstance(use_of_proceeds, str):
            lower_proc = use_of_proceeds.lower()
            if "capex" in lower_proc or "expansion" in lower_proc or "capacity" in lower_proc:
                proceeds_score = 95.0
                positives.append("IPO proceeds allocated to capacity expansion and growth capex")
            elif "debt" in lower_proc or "repayment" in lower_proc:
                proceeds_score = 80.0
                positives.append("IPO proceeds utilized for balance sheet debt reduction")
            elif "general corporate" in lower_proc or "working capital" in lower_proc:
                proceeds_score = 65.0

    # 4. Financial Track Record (pre-IPO audited history)
    track_score = 60.0
    if years_track_record is not None:
        if years_track_record >= 5:
            track_score = 100.0
        elif years_track_record >= 3:
            track_score = 80.0
        else:
            track_score = 45.0
            warnings.append(f"Short pre-IPO track record ({years_track_record} years)")

    # 5. Anchor & Institutional Demand (QIB)
    anchor_score = 75.0
    if subscription_qib is not None:
        if subscription_qib >= 30:
            anchor_score = 95.0
            positives.append(f"Strong institutional conviction (QIB subscription: {subscription_qib:.1f}x)")
        elif subscription_qib >= 10:
            anchor_score = 80.0
        elif subscription_qib < 2.0:
            anchor_score = 50.0

    components = {
        "ipo_valuation": (ipo_val_score, weights.get("ipo_valuation", 0.25)),
        "fresh_issue_purpose": (fresh_score, weights.get("fresh_issue_purpose", 0.20)),
        "ofs_promoter_selling": (ofs_score, weights.get("ofs_promoter_selling", 0.15)),
        "use_of_proceeds": (proceeds_score, weights.get("use_of_proceeds", 0.15)),
        "financial_track_record": (track_score, weights.get("financial_track_record", 0.10)),
        "issue_structure": (80.0, weights.get("issue_structure", 0.05)),
        "anchor_institutional": (anchor_score, weights.get("anchor_institutional", 0.05)),
        "ipo_specific_risks": (75.0, weights.get("ipo_specific_risks", 0.05)),
    }

    final_score, breakdown, missing = calculate_weighted_score(components)

    return {
        "score": final_score,
        "breakdown": breakdown,
        "missing_metrics": missing,
        "positive_factors": positives,
        "negative_factors": negatives,
        "warnings": warnings,
        "raw": {
            "fresh_issue_cr": fresh_issue_cr,
            "ofs_cr": ofs_cr,
            "issue_size_cr": issue_size_cr,
            "subscription_qib": subscription_qib,
            "use_of_proceeds": use_of_proceeds,
        }
    }

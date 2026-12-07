# ──────────────────────────────────────────────────────────────────────
# Scoring Engine – Explainability Engine
# ──────────────────────────────────────────────────────────────────────

from typing import Dict, Any, List, Optional


def build_explanation_payload(
    final_score: float,
    status: str,
    scores_dict: Dict[str, Any],
    positives: List[str],
    negatives: List[str],
    warnings: List[str],
    major_risks: List[str],
    is_critical_override: bool = False,
    override_reason: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Constructs a rich, transparent explainability payload for the dashboard and APIs.
    """
    # Deduplicate while preserving order
    def dedupe(lst):
        seen = set()
        res = []
        for x in lst:
            if x and x not in seen:
                seen.add(x)
                res.append(x)
        return res

    clean_positives = dedupe(positives)
    clean_negatives = dedupe(negatives)
    clean_warnings = dedupe(warnings)
    clean_risks = dedupe(major_risks)

    return {
        "status": status,
        "is_critical_override": is_critical_override,
        "override_reason": override_reason,
        "positive_factors": clean_positives,
        "negative_factors": clean_negatives,
        "warnings": clean_warnings,
        "major_risks": clean_risks,
        "components_summary": {
            "fundamental_quality": scores_dict.get("fundamental_quality_score"),
            "growth": scores_dict.get("growth_score"),
            "profitability": scores_dict.get("profitability_score"),
            "cash_flow": scores_dict.get("cash_flow_score"),
            "balance_sheet": scores_dict.get("balance_sheet_score"),
            "business_quality": scores_dict.get("business_quality_score"),
            "moat": scores_dict.get("moat_score"),
            "governance": scores_dict.get("governance_score"),
            "valuation": scores_dict.get("valuation_score"),
            "ipo_quality": scores_dict.get("ipo_quality_score"),
            "risk": scores_dict.get("risk_score"),
            "confidence": scores_dict.get("confidence_score"),
            "investment_setup": scores_dict.get("investment_setup_score"),
            "score_stability": scores_dict.get("stability_score"),
        }
    }

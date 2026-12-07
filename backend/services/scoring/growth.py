# ──────────────────────────────────────────────────────────────────────
# Scoring Engine – Growth Score (0–100)
# ──────────────────────────────────────────────────────────────────────

from typing import Dict, Any, List, Optional, Tuple
from services.scoring.base import (
    get_scoring_config,
    normalize_descending_bands,
    calculate_weighted_score
)


def calculate_growth_consistency_score(
    revenue_growth_list: List[Optional[float]],
    pat_growth_list: List[Optional[float]],
    config: Dict[str, Any]
) -> Tuple[Optional[float], Dict[str, Any]]:
    """
    Evaluates growth consistency across multiple years.
    Returns score (0–100) and details.
    """
    valid_rev = [g for g in revenue_growth_list if g is not None]
    valid_pat = [g for g in pat_growth_list if g is not None]

    if not valid_rev and not valid_pat:
        return None, {"positive_rev_pct": None, "positive_pat_pct": None}

    pos_rev_count = sum(1 for g in valid_rev if g > 0)
    pos_pat_count = sum(1 for g in valid_pat if g > 0)

    rev_ratio = (pos_rev_count / len(valid_rev)) if valid_rev else 0.5
    pat_ratio = (pos_pat_count / len(valid_pat)) if valid_pat else 0.5
    combined_ratio = (rev_ratio * 0.5) + (pat_ratio * 0.5)

    consistency_bands = config.get("growth", {}).get("consistency_ratios", [
        [1.00, 100], [0.80, 85], [0.60, 65], [0.40, 40], [0.00, 20]
    ])

    score = normalize_descending_bands(combined_ratio, consistency_bands) or 50.0

    return score, {
        "positive_revenue_years": f"{pos_rev_count}/{len(valid_rev)}" if valid_rev else "N/A",
        "positive_pat_years": f"{pos_pat_count}/{len(valid_pat)}" if valid_pat else "N/A",
        "combined_consistency_ratio": round(combined_ratio * 100, 1)
    }


def calculate_growth_score(
    revenue_cagr_3y: Optional[float],
    pat_cagr_3y: Optional[float],
    eps_cagr_3y: Optional[float],
    latest_rev_yoy: Optional[float],
    latest_pat_yoy: Optional[float],
    revenue_growth_history: List[Optional[float]],
    pat_growth_history: List[Optional[float]],
    revenue_cagr_5y: Optional[float] = None,
    pat_cagr_5y: Optional[float] = None,
) -> Dict[str, Any]:
    """
    Calculates 0–100 Growth Score with full explainability.
    """
    config = get_scoring_config()
    growth_cfg = config.get("growth", {})
    weights = growth_cfg.get("weights", {
        "revenue_cagr_3y": 0.25,
        "pat_cagr_3y": 0.25,
        "eps_cagr_3y": 0.15,
        "latest_rev_yoy": 0.10,
        "latest_pat_yoy": 0.10,
        "consistency": 0.15,
    })

    # Sub-scores
    rev_cagr_score = normalize_descending_bands(
        revenue_cagr_3y,
        growth_cfg.get("revenue_cagr_bands", [])
    )
    pat_cagr_score = normalize_descending_bands(
        pat_cagr_3y,
        growth_cfg.get("pat_cagr_bands", [])
    )
    eps_cagr_score = normalize_descending_bands(
        eps_cagr_3y,
        growth_cfg.get("eps_cagr_bands", [])
    )
    rev_yoy_score = normalize_descending_bands(
        latest_rev_yoy,
        growth_cfg.get("revenue_yoy_bands", [])
    )
    pat_yoy_score = normalize_descending_bands(
        latest_pat_yoy,
        growth_cfg.get("pat_yoy_bands", [])
    )

    consistency_score, consistency_meta = calculate_growth_consistency_score(
        revenue_growth_history, pat_growth_history, config
    )

    components = {
        "revenue_cagr_3y": (rev_cagr_score, weights.get("revenue_cagr_3y", 0.25)),
        "pat_cagr_3y": (pat_cagr_score, weights.get("pat_cagr_3y", 0.25)),
        "eps_cagr_3y": (eps_cagr_score, weights.get("eps_cagr_3y", 0.15)),
        "latest_rev_yoy": (rev_yoy_score, weights.get("latest_rev_yoy", 0.10)),
        "latest_pat_yoy": (pat_yoy_score, weights.get("latest_pat_yoy", 0.10)),
        "consistency": (consistency_score, weights.get("consistency", 0.15)),
    }

    final_score, breakdown, missing = calculate_weighted_score(components)

    # 5Y validation check (consistency booster or flag)
    validation_note = None
    if revenue_cagr_5y is not None and revenue_cagr_3y is not None:
        if abs(revenue_cagr_5y - revenue_cagr_3y) > 15:
            validation_note = f"3Y Revenue CAGR ({revenue_cagr_3y}%) deviates noticeably from 5Y CAGR ({revenue_cagr_5y}%)"

    # Factors
    positives = []
    negatives = []
    warnings = []

    if revenue_cagr_3y is not None:
        if revenue_cagr_3y >= 20:
            positives.append(f"Strong 3Y Revenue CAGR: {revenue_cagr_3y:.1f}%")
        elif revenue_cagr_3y < 5:
            negatives.append(f"Sluggish 3Y Revenue CAGR: {revenue_cagr_3y:.1f}%")

    if pat_cagr_3y is not None:
        if pat_cagr_3y >= 25:
            positives.append(f"Impressive 3Y PAT CAGR: {pat_cagr_3y:.1f}%")
        elif pat_cagr_3y < 0:
            negatives.append(f"Negative 3Y PAT CAGR: {pat_cagr_3y:.1f}%")

    if consistency_meta.get("positive_revenue_years"):
        if "0/" in consistency_meta["positive_revenue_years"] or "1/" in consistency_meta["positive_revenue_years"]:
            warnings.append(f"Inconsistent growth: positive revenue in only {consistency_meta['positive_revenue_years']} years")

    if validation_note:
        warnings.append(validation_note)

    return {
        "score": final_score,
        "breakdown": breakdown,
        "missing_metrics": missing,
        "consistency_meta": consistency_meta,
        "positive_factors": positives,
        "negative_factors": negatives,
        "warnings": warnings,
        "raw": {
            "revenue_cagr_3y": revenue_cagr_3y,
            "pat_cagr_3y": pat_cagr_3y,
            "eps_cagr_3y": eps_cagr_3y,
            "latest_rev_yoy": latest_rev_yoy,
            "latest_pat_yoy": latest_pat_yoy,
            "revenue_cagr_5y": revenue_cagr_5y,
            "pat_cagr_5y": pat_cagr_5y,
        }
    }

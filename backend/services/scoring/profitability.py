# ──────────────────────────────────────────────────────────────────────
# Scoring Engine – Profitability Score (0–100)
# ──────────────────────────────────────────────────────────────────────

from typing import Dict, Any, List, Optional
from services.scoring.base import (
    get_scoring_config,
    normalize_descending_bands,
    calculate_weighted_score
)


def calculate_profitability_score(
    roce: Optional[float],
    roe: Optional[float],
    ebitda_margin: Optional[float],
    pat_margin: Optional[float],
    margin_history: List[Optional[float]],
    debt_to_equity: Optional[float] = None,
    equity: Optional[float] = None,
) -> Dict[str, Any]:
    """
    Calculates 0–100 Profitability Score.
    Handles negative equity (ROE=None), high leverage penalty on ROE, and margin consistency.
    """
    config = get_scoring_config()
    prof_cfg = config.get("profitability", {})
    weights = prof_cfg.get("weights", {
        "roce": 0.35,
        "roe": 0.20,
        "ebitda_margin": 0.20,
        "pat_margin": 0.15,
        "margin_consistency": 0.10,
    })

    positives = []
    negatives = []
    warnings = []

    # Check negative equity
    valid_roe = roe
    if equity is not None and equity <= 0:
        valid_roe = None
        warnings.append("Negative net worth / equity detected: ROE is not meaningful")

    # ROCE Score
    roce_score = normalize_descending_bands(roce, prof_cfg.get("roce_bands", []))

    # ROE Score with leverage adjustment
    roe_score = normalize_descending_bands(valid_roe, prof_cfg.get("roe_bands", []))
    if roe_score is not None and debt_to_equity is not None:
        lev_cfg = prof_cfg.get("leverage_adjustment", {})
        high_de = lev_cfg.get("high_de_threshold", 1.5)
        extreme_de = lev_cfg.get("extreme_de_threshold", 2.0)

        if debt_to_equity > extreme_de:
            penalty = lev_cfg.get("penalty_factor_extreme", 0.60)
            roe_score = round(roe_score * penalty, 2)
            warnings.append(f"ROE score discounted due to extreme leverage (D/E: {debt_to_equity:.2f}x)")
        elif debt_to_equity > high_de:
            penalty = lev_cfg.get("penalty_factor_high", 0.80)
            roe_score = round(roe_score * penalty, 2)
            warnings.append(f"ROE score adjusted due to high debt (D/E: {debt_to_equity:.2f}x)")

    # EBITDA Margin Score
    ebitda_margin_score = normalize_descending_bands(
        ebitda_margin, prof_cfg.get("ebitda_margin_bands", [])
    )

    # PAT Margin Score
    pat_margin_score = normalize_descending_bands(
        pat_margin, prof_cfg.get("pat_margin_bands", [])
    )

    # Margin consistency
    valid_margins = [m for m in margin_history if m is not None]
    if len(valid_margins) >= 2:
        # Check standard deviation or stability
        avg_m = sum(valid_margins) / len(valid_margins)
        variance = sum((m - avg_m) ** 2 for m in valid_margins) / len(valid_margins)
        std_dev = variance ** 0.5
        if std_dev <= 2.0:
            margin_consistency_score = 100.0
        elif std_dev <= 4.0:
            margin_consistency_score = 80.0
        elif std_dev <= 8.0:
            margin_consistency_score = 55.0
        else:
            margin_consistency_score = 30.0
    elif len(valid_margins) == 1:
        margin_consistency_score = 70.0
    else:
        margin_consistency_score = None

    components = {
        "roce": (roce_score, weights.get("roce", 0.35)),
        "roe": (roe_score, weights.get("roe", 0.20)),
        "ebitda_margin": (ebitda_margin_score, weights.get("ebitda_margin", 0.20)),
        "pat_margin": (pat_margin_score, weights.get("pat_margin", 0.15)),
        "margin_consistency": (margin_consistency_score, weights.get("margin_consistency", 0.10)),
    }

    final_score, breakdown, missing = calculate_weighted_score(components)

    if roce is not None:
        if roce >= 20:
            positives.append(f"High Return on Capital Employed (ROCE): {roce:.1f}%")
        elif roce < 8:
            negatives.append(f"Sub-par ROCE: {roce:.1f}%")

    if valid_roe is not None:
        if valid_roe >= 20:
            positives.append(f"Robust Return on Equity (ROE): {valid_roe:.1f}%")
        elif valid_roe < 8:
            negatives.append(f"Low ROE: {valid_roe:.1f}%")

    if ebitda_margin is not None:
        if ebitda_margin >= 20:
            positives.append(f"Healthy EBITDA margin: {ebitda_margin:.1f}%")
        elif ebitda_margin < 8:
            negatives.append(f"Thin EBITDA margin: {ebitda_margin:.1f}%")

    return {
        "score": final_score,
        "breakdown": breakdown,
        "missing_metrics": missing,
        "positive_factors": positives,
        "negative_factors": negatives,
        "warnings": warnings,
        "raw": {
            "roce": roce,
            "roe": valid_roe,
            "ebitda_margin": ebitda_margin,
            "pat_margin": pat_margin,
            "debt_to_equity": debt_to_equity,
        }
    }

# ──────────────────────────────────────────────────────────────────────
# Scoring Engine – Cash Flow Quality Score (0–100)
# ──────────────────────────────────────────────────────────────────────

from typing import Dict, Any, List, Optional
from services.scoring.base import (
    get_scoring_config,
    normalize_descending_bands,
    calculate_weighted_score
)


def calculate_cash_flow_score(
    cfo_to_pat_avg: Optional[float],
    fcf_history: List[Optional[float]],
    cfo_history: List[Optional[float]],
    pat_history: List[Optional[float]],
    latest_cfo: Optional[float],
    latest_pat: Optional[float],
    latest_fcf: Optional[float],
    receivable_days: Optional[float] = None,
    inventory_days: Optional[float] = None,
    cash_conversion_cycle: Optional[float] = None,
    revenue_growth_yoy: Optional[float] = None,
    capex_to_revenue: Optional[float] = None,
) -> Dict[str, Any]:
    """
    Calculates 0–100 Cash Flow Quality Score.
    Detects cash flow divergence (PAT up, CFO flat/down), expansion vs deterioration,
    and working capital drag.
    """
    config = get_scoring_config()
    cf_cfg = config.get("cash_flow", {})
    weights = cf_cfg.get("weights", {
        "cfo_to_pat": 0.40,
        "fcf_consistency": 0.25,
        "cfo_growth": 0.15,
        "fcf_to_pat": 0.10,
        "working_capital_quality": 0.10,
    })

    positives = []
    negatives = []
    warnings = []

    # 1. CFO / PAT conversion score
    cfo_pat_score = normalize_descending_bands(
        cfo_to_pat_avg, cf_cfg.get("cfo_to_pat_bands", [])
    )

    # 2. FCF Consistency (% of positive FCF years)
    valid_fcf = [f for f in fcf_history if f is not None]
    if valid_fcf:
        pos_fcf_count = sum(1 for f in valid_fcf if f > 0)
        fcf_pos_pct = pos_fcf_count / len(valid_fcf)
        if fcf_pos_pct >= 0.8:
            fcf_consistency_score = 100.0
        elif fcf_pos_pct >= 0.6:
            fcf_consistency_score = 80.0
        elif fcf_pos_pct >= 0.4:
            fcf_consistency_score = 50.0
        else:
            fcf_consistency_score = 25.0
    else:
        fcf_consistency_score = None

    # 3. CFO Growth
    valid_cfo = [c for c in cfo_history if c is not None]
    cfo_growth_score = None
    if len(valid_cfo) >= 2 and valid_cfo[0] is not None and valid_cfo[0] != 0:
        cfo_change = ((valid_cfo[-1] - valid_cfo[0]) / abs(valid_cfo[0])) * 100
        if cfo_change >= 25:
            cfo_growth_score = 100.0
        elif cfo_change >= 10:
            cfo_growth_score = 80.0
        elif cfo_change >= 0:
            cfo_growth_score = 60.0
        elif cfo_change >= -20:
            cfo_growth_score = 40.0
        else:
            cfo_growth_score = 15.0

    # 4. FCF / PAT conversion
    fcf_to_pat_score = None
    if latest_fcf is not None and latest_pat is not None and latest_pat > 0:
        fcf_pat_ratio = (latest_fcf / latest_pat) * 100
        fcf_to_pat_score = normalize_descending_bands(
            fcf_pat_ratio, cf_cfg.get("fcf_to_pat_bands", [])
        )
    elif latest_fcf is not None and latest_fcf > 0:
        fcf_to_pat_score = 75.0

    # 5. Working capital quality
    wc_cfg = cf_cfg.get("working_capital", {})
    wc_points = []
    if receivable_days is not None:
        rec_good = wc_cfg.get("receivable_days_good", 60)
        rec_warn = wc_cfg.get("receivable_days_warn", 90)
        if receivable_days <= rec_good:
            wc_points.append(100.0)
        elif receivable_days <= rec_warn:
            wc_points.append(70.0)
        else:
            wc_points.append(30.0)
            warnings.append(f"Elevated receivable days: {receivable_days:.0f} days")

    if cash_conversion_cycle is not None:
        ccc_good = wc_cfg.get("ccc_good", 45)
        ccc_warn = wc_cfg.get("ccc_warn", 90)
        if cash_conversion_cycle <= ccc_good:
            wc_points.append(100.0)
        elif cash_conversion_cycle <= ccc_warn:
            wc_points.append(75.0)
        else:
            wc_points.append(40.0)

    working_capital_score = sum(wc_points) / len(wc_points) if wc_points else None

    # Check for productive capex vs deterioration
    is_growth_capex = False
    if latest_fcf is not None and latest_fcf < 0 and latest_cfo is not None and latest_cfo > 0:
        if capex_to_revenue is not None and capex_to_revenue > 15 and revenue_growth_yoy and revenue_growth_yoy > 15:
            is_growth_capex = True
            positives.append(f"Productive growth capex identified ({capex_to_revenue:.1f}% of revenue) supporting capacity expansion")
            # Soften FCF consistency penalty
            if fcf_consistency_score is not None and fcf_consistency_score < 60:
                fcf_consistency_score = 65.0

    # Cash Flow Divergence Warning
    if latest_pat is not None and latest_pat > 0 and latest_cfo is not None and latest_cfo <= 0:
        warnings.append("Profit growth is not converting into operating cash flow (Positive PAT but Negative CFO)")
        if cfo_pat_score is not None:
            cfo_pat_score = min(cfo_pat_score, 15.0)

    components = {
        "cfo_to_pat": (cfo_pat_score, weights.get("cfo_to_pat", 0.40)),
        "fcf_consistency": (fcf_consistency_score, weights.get("fcf_consistency", 0.25)),
        "cfo_growth": (cfo_growth_score, weights.get("cfo_growth", 0.15)),
        "fcf_to_pat": (fcf_to_pat_score, weights.get("fcf_to_pat", 0.10)),
        "working_capital_quality": (working_capital_score, weights.get("working_capital_quality", 0.10)),
    }

    final_score, breakdown, missing = calculate_weighted_score(components)

    if cfo_to_pat_avg is not None:
        if cfo_to_pat_avg >= 90:
            positives.append(f"Excellent Cash Conversion: CFO/PAT average {cfo_to_pat_avg:.1f}%")
        elif cfo_to_pat_avg < 50:
            negatives.append(f"Weak Cash Conversion: CFO/PAT average {cfo_to_pat_avg:.1f}%")

    if latest_fcf is not None and latest_fcf > 0:
        positives.append(f"Positive Free Cash Flow generation: ₹{latest_fcf:.1f} Cr")
    elif not is_growth_capex and latest_fcf is not None and latest_fcf < 0:
        negatives.append("Negative Free Cash Flow in latest reported period")

    return {
        "score": final_score,
        "breakdown": breakdown,
        "missing_metrics": missing,
        "positive_factors": positives,
        "negative_factors": negatives,
        "warnings": warnings,
        "is_growth_capex": is_growth_capex,
        "raw": {
            "cfo_to_pat_avg": cfo_to_pat_avg,
            "latest_cfo": latest_cfo,
            "latest_pat": latest_pat,
            "latest_fcf": latest_fcf,
            "receivable_days": receivable_days,
            "cash_conversion_cycle": cash_conversion_cycle,
        }
    }

# ──────────────────────────────────────────────────────────────────────
# Scoring Engine – Balance Sheet Score (0–100)
# ──────────────────────────────────────────────────────────────────────

from typing import Dict, Any, List, Optional
from services.scoring.base import (
    get_scoring_config,
    normalize_ascending_bands,
    normalize_descending_bands,
    calculate_weighted_score
)


def calculate_balance_sheet_score(
    debt_to_equity: Optional[float],
    net_debt_to_ebitda: Optional[float],
    interest_coverage: Optional[float],
    current_ratio: Optional[float],
    debt_history: List[Optional[float]],
    equity: Optional[float] = None,
    is_financial_sector: bool = False,
) -> Dict[str, Any]:
    """
    Calculates 0–100 Balance Sheet Score.
    Handles negative equity, bank/NBFC exemptions, and multi-year deleveraging trends.
    """
    config = get_scoring_config()
    bs_cfg = config.get("balance_sheet", {})
    weights = bs_cfg.get("weights", {
        "debt_to_equity": 0.30,
        "net_debt_to_ebitda": 0.20,
        "interest_coverage": 0.20,
        "debt_trend": 0.20,
        "liquidity": 0.10,
    })

    positives = []
    negatives = []
    warnings = []

    # Financial Sector Exemption
    if is_financial_sector:
        # Banks / NBFCs have high leverage structurally (deposits & borrowings)
        # We exempt them from standard D/E penalty and substitute with liquidity / coverage
        de_score = 80.0
    elif equity is not None and equity <= 0:
        de_score = 0.0
        warnings.append("Critical balance sheet risk: Negative Net Worth / Book Equity")
    else:
        de_score = normalize_ascending_bands(
            debt_to_equity, bs_cfg.get("debt_to_equity_bands", [])
        )

    # Net Debt / EBITDA Score
    net_debt_score = None
    if not is_financial_sector:
        if net_debt_to_ebitda is not None:
            if net_debt_to_ebitda <= 0:
                net_debt_score = 100.0  # Net cash positive company!
            else:
                net_debt_score = normalize_ascending_bands(
                    net_debt_to_ebitda, bs_cfg.get("net_debt_to_ebitda_bands", [])
                )

    # Interest Coverage Score
    int_cov_score = None
    if interest_coverage is not None:
        if interest_coverage >= 999:
            int_cov_score = 100.0  # Zero finance cost / debt free
        else:
            int_cov_score = normalize_descending_bands(
                interest_coverage, bs_cfg.get("interest_coverage_bands", [])
            )

    # Debt Trend (is debt decreasing or under control?)
    valid_debt = [d for d in debt_history if d is not None]
    debt_trend_score = None
    if len(valid_debt) >= 2 and valid_debt[0] is not None:
        first_debt = valid_debt[0]
        latest_debt = valid_debt[-1]
        if first_debt > 0:
            debt_pct_change = ((latest_debt - first_debt) / first_debt) * 100
            if debt_pct_change <= -20:
                debt_trend_score = 100.0  # Rapid deleveraging
                positives.append("Company actively deleveraging debt over time")
            elif debt_pct_change <= 0:
                debt_trend_score = 85.0
            elif debt_pct_change <= 25:
                debt_trend_score = 65.0
            elif debt_pct_change <= 50:
                debt_trend_score = 45.0
            else:
                debt_trend_score = 20.0
                warnings.append("Significant debt accumulation over recent years")
        elif latest_debt == 0:
            debt_trend_score = 100.0  # Consistently debt-free
    elif len(valid_debt) == 1 and valid_debt[0] == 0:
        debt_trend_score = 100.0

    # Liquidity (Current ratio)
    liquidity_score = normalize_descending_bands(
        current_ratio, bs_cfg.get("current_ratio_bands", [])
    )

    components = {
        "debt_to_equity": (de_score, weights.get("debt_to_equity", 0.30)),
        "net_debt_to_ebitda": (net_debt_score, weights.get("net_debt_to_ebitda", 0.20)),
        "interest_coverage": (int_cov_score, weights.get("interest_coverage", 0.20)),
        "debt_trend": (debt_trend_score, weights.get("debt_trend", 0.20)),
        "liquidity": (liquidity_score, weights.get("liquidity", 0.10)),
    }

    final_score, breakdown, missing = calculate_weighted_score(components)

    if debt_to_equity is not None and not is_financial_sector:
        if debt_to_equity <= 0.20:
            positives.append(f"Prudent balance sheet: Debt-to-Equity is {debt_to_equity:.2f}x (Virtually debt-free)")
        elif debt_to_equity > 1.50:
            negatives.append(f"High balance sheet leverage: Debt-to-Equity is {debt_to_equity:.2f}x")

    if interest_coverage is not None:
        if interest_coverage >= 10:
            positives.append(f"Comfortable interest coverage: {interest_coverage:.1f}x")
        elif interest_coverage < 2.0:
            negatives.append(f"Tense interest coverage: {interest_coverage:.1f}x")

    return {
        "score": final_score,
        "breakdown": breakdown,
        "missing_metrics": missing,
        "positive_factors": positives,
        "negative_factors": negatives,
        "warnings": warnings,
        "raw": {
            "debt_to_equity": debt_to_equity,
            "net_debt_to_ebitda": net_debt_to_ebitda,
            "interest_coverage": interest_coverage,
            "current_ratio": current_ratio,
        }
    }

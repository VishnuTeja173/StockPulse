# ──────────────────────────────────────────────────────────────────────
# Listing Day Decision Engine (Mainboard & SME)
# Evaluates whether an investor should BUY, WAIT FOR DIP, or AVOID on Day 1
# ──────────────────────────────────────────────────────────────────────

from typing import Dict, Any, Optional


def evaluate_listing_day_decision(
    segment: str,
    issue_price: Optional[float],
    listing_price: Optional[float],
    listing_gain_pct: Optional[float],
    gmp_inr: Optional[float],
    sub_total: Optional[float],
    sub_qib: Optional[float],
    sub_retail: Optional[float],
    fresh_issue_cr: Optional[float],
    ofs_cr: Optional[float],
    fundamental_score: Optional[float],
    momentum_score: Optional[float],
    cfo_pat_ratio: Optional[float] = None,
) -> Dict[str, Any]:
    """
    Evaluates listing day dynamics and provides an explainable research decision:
    - STRONG SETUP (Favorable Listing Day Entry)
    - MOMENTUM TRADE (High Hype / Trailing Stop Recommended)
    - WAIT FOR DIP (Overheated Listing Pop / Profit Booking Risk)
    - AVOID / HIGH RISK (Supply Overhang / Weak Demand / Quality Issues)
    """
    reasons_positive = []
    reasons_cautious = []

    # Calculate float overhang
    total_issue = (fresh_issue_cr or 0.0) + (ofs_cr or 0.0)
    ofs_pct = (ofs_cr / total_issue * 100.0) if total_issue > 0 else 0.0

    # 1. Demand & Quality Assessment
    high_qib = sub_qib is not None and sub_qib >= 25.0
    high_total_sub = sub_total is not None and sub_total >= 30.0
    weak_sub = sub_total is not None and sub_total < 3.0
    strong_fund = fundamental_score is not None and fundamental_score >= 70.0
    weak_fund = fundamental_score is not None and fundamental_score < 45.0

    gain = listing_gain_pct if listing_gain_pct is not None else (
        ((gmp_inr / issue_price) * 100.0) if (gmp_inr is not None and issue_price and issue_price > 0) else 0.0
    )

    if high_qib:
        reasons_positive.append(f"Strong institutional dominance (QIB: {sub_qib:.1f}x)")
    if ofs_pct <= 20.0:
        reasons_positive.append("Clean issue structure with minimal OFS supply overhang (<20%)")
    elif ofs_pct >= 70.0:
        reasons_cautious.append(f"Heavy promoter/investor exit ({ofs_pct:.0f}% OFS supply overhang)")

    if strong_fund:
        reasons_positive.append(f"High fundamental quality score ({fundamental_score:.0f}/100)")
    elif weak_fund:
        reasons_cautious.append(f"Weak financial fundamentals ({fundamental_score:.0f}/100)")

    if cfo_pat_ratio is not None and cfo_pat_ratio > 80.0:
        reasons_positive.append(f"Strong cash-conversion quality (CFO/PAT: {cfo_pat_ratio:.0f}%)")
    elif cfo_pat_ratio is not None and cfo_pat_ratio < 0:
        reasons_cautious.append("Negative operating cash flow relative to accounting PAT")

    if gain > 70.0:
        reasons_cautious.append(f"Massive listing pop (+{gain:.1f}%), elevated risk of Day 1 profit booking")
    elif gain < 0:
        reasons_cautious.append(f"Discount listing ({gain:.1f}%), lack of secondary market demand")

    # Decision Logic
    if weak_sub or ofs_pct >= 85.0 or (weak_fund and gain < 10.0):
        decision = "AVOID / HIGH RISK"
        summary = "Unfavorable listing day setup. Subdued institutional interest or heavy OFS supply presents downside risk."
        badge_color = "#ef4444"
    elif gain > 65.0:
        if strong_fund:
            decision = "WAIT FOR DIP"
            summary = "Fundamentally sound business, but extreme listing pop suggests waiting for post-listing cooling/lock-in dips."
            badge_color = "#f59e0b"
        else:
            decision = "MOMENTUM TRADE"
            summary = "High retail/speculative momentum. Not recommended for long-term buy; only suitable for strict risk-managed momentum trades."
            badge_color = "#06b6d4"
    elif strong_fund and (high_qib or high_total_sub) and ofs_pct < 50.0 and gain >= 0 and gain <= 50.0:
        decision = "STRONG SETUP"
        summary = "Favorable listing day opportunity: Robust institutional backing, sound fundamentals, and reasonable listing valuation."
        badge_color = "#22c55e"
    elif high_total_sub and gain >= 15.0:
        decision = "MOMENTUM TRADE"
        summary = "Good initial post-listing traction. Favorable for short-term swing, maintain trailing stop."
        badge_color = "#3b82f6"
    else:
        decision = "WATCH / NEUTRAL"
        summary = "Balanced risk-reward. Monitor initial 3-day volume and price discovery before taking a position."
        badge_color = "#94a3b8"

    # SME specific adjustment
    if segment == "SME":
        if gain > 100.0:
            decision = "MOMENTUM TRADE"
            reasons_cautious.append("SME circuit-limits and illiquidity lot sizes require heightened exit discipline.")

    return {
        "decision": decision,
        "summary": summary,
        "badge_color": badge_color,
        "listing_gain_pct": gain,
        "ofs_pct": round(ofs_pct, 1),
        "positive_reasons": reasons_positive,
        "cautious_reasons": reasons_cautious,
    }

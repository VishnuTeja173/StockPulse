# ──────────────────────────────────────────────────────────────────────
# Scoring Engine – Valuation Score (0–100)
# ──────────────────────────────────────────────────────────────────────

from typing import Dict, Any, List, Optional
from services.scoring.base import (
    get_scoring_config,
    normalize_ascending_bands,
    calculate_weighted_score
)
from services.scoring.sector_profiles import get_sector_profile


def calculate_valuation_score(
    pe_ratio: Optional[float],
    ev_ebitda: Optional[float],
    price_to_book: Optional[float],
    peer_median_pe: Optional[float] = None,
    peer_median_ev_ebitda: Optional[float] = None,
    peer_median_pb: Optional[float] = None,
    historical_median_pe: Optional[float] = None,
    historical_percentile: Optional[float] = None,
    eps_growth_historical: Optional[float] = None,
    price_to_sales: Optional[float] = None,
    pat: Optional[float] = None,
    ebitda: Optional[float] = None,
    sector: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Calculates 0–100 Valuation Score.
    Handles negative earnings (P/E = N/A), negative EBITDA (EV/EBITDA = N/A),
    sector-specific valuation metrics (P/B for Banks/NBFCs), peer relative premiums/discounts,
    and PEG relationship.
    """
    config = get_scoring_config()
    val_cfg = config.get("valuation", {})
    weights = val_cfg.get("weights", {
        "pe_vs_peers": 0.25,
        "ev_ebitda_vs_peers": 0.20,
        "sector_appropriate": 0.15,
        "growth_vs_valuation": 0.20,
        "historical_valuation": 0.20,
    })

    profile = get_sector_profile(sector)
    positives = []
    negatives = []
    warnings = []

    # 1. P/E vs Peers
    pe_peer_score = None
    pe_premium_pct = None
    # Validate negative earnings
    valid_pe = pe_ratio
    if pat is not None and pat <= 0:
        valid_pe = None
        warnings.append("Company is loss-making (PAT <= 0): P/E is N/A")

    if valid_pe is not None and peer_median_pe is not None and peer_median_pe > 0:
        pe_premium_pct = ((valid_pe - peer_median_pe) / peer_median_pe) * 100
        pe_peer_score = normalize_ascending_bands(
            pe_premium_pct, val_cfg.get("peer_comparison_bands", [])
        )
        if pe_premium_pct <= -10:
            positives.append(f"Valuation discount: P/E ({valid_pe:.1f}x) is {abs(pe_premium_pct):.1f}% below peer median ({peer_median_pe:.1f}x)")
        elif pe_premium_pct > 20:
            negatives.append(f"Valuation premium: P/E ({valid_pe:.1f}x) is {pe_premium_pct:.1f}% above peer median ({peer_median_pe:.1f}x)")
            warnings.append(f"Current P/E is {pe_premium_pct:.1f}% above peer median")
    elif valid_pe is not None:
        # Fallback if no peer median available: standalone band
        if valid_pe <= 15:
            pe_peer_score = 90.0
        elif valid_pe <= 25:
            pe_peer_score = 75.0
        elif valid_pe <= 40:
            pe_peer_score = 55.0
        else:
            pe_peer_score = 30.0

    # 2. EV/EBITDA vs Peers
    ev_peer_score = None
    ev_premium_pct = None
    valid_ev = ev_ebitda
    if ebitda is not None and ebitda <= 0:
        valid_ev = None
        warnings.append("Negative EBITDA: EV/EBITDA is N/A")

    if valid_ev is not None and peer_median_ev_ebitda is not None and peer_median_ev_ebitda > 0:
        ev_premium_pct = ((valid_ev - peer_median_ev_ebitda) / peer_median_ev_ebitda) * 100
        ev_peer_score = normalize_ascending_bands(
            ev_premium_pct, val_cfg.get("peer_comparison_bands", [])
        )
    elif valid_ev is not None:
        if valid_ev <= 10:
            ev_peer_score = 90.0
        elif valid_ev <= 18:
            ev_peer_score = 75.0
        elif valid_ev <= 28:
            ev_peer_score = 55.0
        else:
            ev_peer_score = 30.0

    # 3. Sector-Appropriate Valuation
    sector_val_score = None
    if profile.is_financial:
        # For Banks / NBFCs: P/B is paramount
        if price_to_book is not None and peer_median_pb is not None and peer_median_pb > 0:
            pb_premium = ((price_to_book - peer_median_pb) / peer_median_pb) * 100
            sector_val_score = normalize_ascending_bands(
                pb_premium, val_cfg.get("peer_comparison_bands", [])
            )
        elif price_to_book is not None:
            sector_val_score = 85.0 if price_to_book <= 2.0 else 55.0 if price_to_book <= 3.5 else 30.0
    else:
        # For non-financial: blended EV/EBITDA or P/E
        sector_val_score = ev_peer_score if ev_peer_score is not None else pe_peer_score

    # 4. Growth vs Valuation (PEG)
    peg_score = None
    peg_ratio = None
    growth_label = "Historical EPS CAGR"
    if valid_pe is not None and eps_growth_historical is not None and eps_growth_historical > 0:
        peg_ratio = valid_pe / eps_growth_historical
        peg_score = normalize_ascending_bands(peg_ratio, val_cfg.get("peg_bands", []))
        if peg_ratio <= 1.0:
            positives.append(f"Attractive Growth-adjusted valuation: PEG is {peg_ratio:.2f}x ({growth_label})")
        elif peg_ratio > 2.5:
            negatives.append(f"Elevated PEG ratio: {peg_ratio:.2f}x ({growth_label})")

    # 5. Historical Valuation (Post-listing percentile)
    historical_val_score = None
    if historical_percentile is not None:
        # Lower percentile = currently trading below historical averages
        historical_val_score = max(10.0, min(100.0, 100.0 - historical_percentile))
    elif historical_median_pe is not None and valid_pe is not None:
        hist_diff = ((valid_pe - historical_median_pe) / historical_median_pe) * 100
        historical_val_score = normalize_ascending_bands(
            hist_diff, val_cfg.get("peer_comparison_bands", [])
        )
    else:
        # Newly listed company: historical valuation is N/A!
        historical_val_score = None

    components = {
        "pe_vs_peers": (pe_peer_score, weights.get("pe_vs_peers", 0.25)),
        "ev_ebitda_vs_peers": (ev_peer_score, weights.get("ev_ebitda_vs_peers", 0.20)),
        "sector_appropriate": (sector_val_score, weights.get("sector_appropriate", 0.15)),
        "growth_vs_valuation": (peg_score, weights.get("growth_vs_valuation", 0.20)),
        "historical_valuation": (historical_val_score, weights.get("historical_valuation", 0.20)),
    }

    final_score, breakdown, missing = calculate_weighted_score(components)

    return {
        "score": final_score,
        "breakdown": breakdown,
        "missing_metrics": missing,
        "positive_factors": positives,
        "negative_factors": negatives,
        "warnings": warnings,
        "peg_ratio": round(peg_ratio, 2) if peg_ratio is not None else None,
        "growth_metric_used": growth_label if peg_ratio is not None else None,
        "pe_premium_pct": round(pe_premium_pct, 1) if pe_premium_pct is not None else None,
        "raw": {
            "pe_ratio": valid_pe,
            "ev_ebitda": valid_ev,
            "price_to_book": price_to_book,
            "price_to_sales": price_to_sales,
            "peer_median_pe": peer_median_pe,
            "peer_median_ev_ebitda": peer_median_ev_ebitda,
        }
    }

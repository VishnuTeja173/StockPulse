# ──────────────────────────────────────────────────────────────────────
# Scoring Engine – Base Utilities & Normalization Helpers
# ──────────────────────────────────────────────────────────────────────

import os
import yaml
from typing import Dict, Any, List, Optional, Tuple

_CONFIG_CACHE: Optional[Dict[str, Any]] = None


def get_scoring_config(reload: bool = False) -> Dict[str, Any]:
    """
    Load scoring configuration from config/scoring.yaml.
    Caches the parsed config unless reload is True.
    """
    global _CONFIG_CACHE
    if _CONFIG_CACHE is not None and not reload:
        return _CONFIG_CACHE

    config_path = os.path.join(
        os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
        "config",
        "scoring.yaml"
    )

    try:
        with open(config_path, "r", encoding="utf-8") as f:
            _CONFIG_CACHE = yaml.safe_load(f)
    except Exception as e:
        # Fallback default empty dict if file read fails
        _CONFIG_CACHE = {}

    return _CONFIG_CACHE


def normalize_descending_bands(value: Optional[float], bands: List[List[float]]) -> Optional[float]:
    """
    Normalizes a metric where higher is better using descending threshold bands.
    Each band is [threshold, score].
    Example: [[30.0, 100], [25.0, 90], [20.0, 80], ..., [-9999.0, 0]]
    """
    if value is None:
        return None

    try:
        val = float(value)
    except (ValueError, TypeError):
        return None

    for threshold, score in bands:
        if val >= threshold:
            return float(score)

    return float(bands[-1][1]) if bands else 0.0


def normalize_ascending_bands(value: Optional[float], bands: List[List[float]]) -> Optional[float]:
    """
    Normalizes a metric where lower is better (e.g. Debt/Equity).
    Each band is [threshold, score].
    Example: [[0.20, 100], [0.40, 90], [0.60, 80], ..., [9999.0, 0]]
    """
    if value is None:
        return None

    try:
        val = float(value)
    except (ValueError, TypeError):
        return None

    for threshold, score in bands:
        if val <= threshold:
            return float(score)

    return float(bands[-1][1]) if bands else 0.0


def calculate_weighted_score(
    components: Dict[str, Tuple[Optional[float], float]]
) -> Tuple[Optional[float], Dict[str, float], List[str]]:
    """
    Calculates a weighted average score from components.
    components is a dict: {name: (score_0_to_100_or_none, weight)}
    
    If any metric is missing (None):
    - It is NOT treated as zero.
    - The weight is redistributed proportionally among available metrics.
    - If no metrics are available, returns (None, {}, missing_keys).
    """
    available_score_sum = 0.0
    available_weight_sum = 0.0
    missing_metrics = []
    normalized_breakdown = {}

    for name, (score, weight) in components.items():
        if score is not None:
            available_score_sum += score * weight
            available_weight_sum += weight
            normalized_breakdown[name] = round(score, 2)
        else:
            missing_metrics.append(name)

    if available_weight_sum <= 0:
        return None, {}, missing_metrics

    # Redistribute weights proportionally
    final_score = round(available_score_sum / available_weight_sum, 2)
    return max(0.0, min(100.0, final_score)), normalized_breakdown, missing_metrics

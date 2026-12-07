# ──────────────────────────────────────────────────────────────────────
# Historical Similar IPO Engine
# Finds historically similar IPOs based purely on information available
# on or before the target IPO's decision date (Strict Point-In-Time)
# ──────────────────────────────────────────────────────────────────────

from dataclasses import dataclass, asdict
from typing import Dict, Any, List, Optional
import math
import numpy as np


@dataclass
class SimilarIpoMatch:
    record_id: str
    company: str
    listing_date: str
    sector: str
    similarity_score_pct: float       # 0 - 100%
    issue_size_cr: float
    qib_subscription_x: Optional[float]
    return_30d_pct: Optional[float]
    target_30d_20_plus: Optional[int]
    target_30d_30_plus: Optional[int]
    target_30d_40_plus: Optional[int]
    max_drawdown_30d_pct: Optional[float]


@dataclass
class SimilarIpoSummary:
    """
    Historical analogue statistics for an IPO prior to listing.
    """
    target_record_id: str
    target_company: str
    decision_date: str
    number_of_similar_ipos: int
    similar_ipos: List[Dict[str, Any]]
    
    similar_ipo_30d_median_return_pct: Optional[float] = None
    similar_ipo_30d_mean_return_pct: Optional[float] = None
    similar_ipo_30d_max_return_pct: Optional[float] = None
    similar_ipo_30d_min_return_pct: Optional[float] = None
    similar_ipo_median_drawdown_pct: Optional[float] = None

    similar_ipo_20_plus_rate_pct: Optional[float] = None
    similar_ipo_30_plus_rate_pct: Optional[float] = None
    similar_ipo_40_plus_rate_pct: Optional[float] = None
    similar_ipo_50_plus_rate_pct: Optional[float] = None

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


class SimilarIpoEngine:
    """
    Calculates multi-dimensional Euclidean similarity across historical IPOs.
    Guarantees no lookahead by filtering candidates strictly to prior listing dates.
    """

    @classmethod
    def compute_similarity(
        cls,
        target_features: Dict[str, Any],
        historical_universe: List[Dict[str, Any]],  # List of {features: ..., outcome: ...}
        top_k: int = 5,
    ) -> SimilarIpoSummary:
        """
        Finds the top K most similar historical IPOs listed strictly before target's decision date.
        """
        target_date = target_features.get("decision_date", "9999-12-31")
        target_id = target_features.get("record_id", "")
        target_company = target_features.get("company", "")

        candidates = []
        for item in historical_universe:
            feat = item.get("features", {})
            out = item.get("outcomes", {})
            c_date = feat.get("decision_date") or out.get("listing_date")
            c_id = feat.get("record_id")

            # Point-in-time check: Must have listed BEFORE target decision date and not be self
            if not c_date or c_date >= target_date or c_id == target_id:
                continue

            # Calculate similarity distance
            dist = cls._calculate_distance(target_features, feat)
            sim_pct = round(max(0.0, min(100.0, 100.0 / (1.0 + dist))), 1)

            candidates.append({
                "match": SimilarIpoMatch(
                    record_id=c_id,
                    company=feat.get("company", ""),
                    listing_date=c_date,
                    sector=feat.get("sector", ""),
                    similarity_score_pct=sim_pct,
                    issue_size_cr=feat.get("issue_size_cr", 0.0),
                    qib_subscription_x=feat.get("qib_subscription_x"),
                    return_30d_pct=out.get("return_30d_pct"),
                    target_30d_20_plus=out.get("target_30d_20_plus"),
                    target_30d_30_plus=out.get("target_30d_30_plus"),
                    target_30d_40_plus=out.get("target_30d_40_plus"),
                    max_drawdown_30d_pct=out.get("maximum_drawdown_within_30d_pct"),
                ),
                "dist": dist,
            })

        # Sort by smallest distance (highest similarity)
        candidates.sort(key=lambda x: x["dist"])
        top_matches = [c["match"] for c in candidates[:top_k]]

        if not top_matches:
            return SimilarIpoSummary(
                target_record_id=target_id,
                target_company=target_company,
                decision_date=target_date,
                number_of_similar_ipos=0,
                similar_ipos=[],
            )

        # Compute aggregate historical statistics from analogues
        ret_30d_list = [m.return_30d_pct for m in top_matches if m.return_30d_pct is not None]
        dd_list = [m.max_drawdown_30d_pct for m in top_matches if m.max_drawdown_30d_pct is not None]

        n_valid = len(ret_30d_list)
        if n_valid > 0:
            median_ret = round(float(np.median(ret_30d_list)), 2)
            mean_ret = round(float(np.mean(ret_30d_list)), 2)
            max_ret = round(float(np.max(ret_30d_list)), 2)
            min_ret = round(float(np.min(ret_30d_list)), 2)

            rate_20 = round(sum(1 for r in ret_30d_list if r >= 20.0) / n_valid * 100.0, 1)
            rate_30 = round(sum(1 for r in ret_30d_list if r >= 30.0) / n_valid * 100.0, 1)
            rate_40 = round(sum(1 for r in ret_30d_list if r >= 40.0) / n_valid * 100.0, 1)
            rate_50 = round(sum(1 for r in ret_30d_list if r >= 50.0) / n_valid * 100.0, 1)
        else:
            median_ret = mean_ret = max_ret = min_ret = None
            rate_20 = rate_30 = rate_40 = rate_50 = None

        median_dd = round(float(np.median(dd_list)), 2) if dd_list else None

        return SimilarIpoSummary(
            target_record_id=target_id,
            target_company=target_company,
            decision_date=target_date,
            number_of_similar_ipos=len(top_matches),
            similar_ipos=[asdict(m) for m in top_matches],
            similar_ipo_30d_median_return_pct=median_ret,
            similar_ipo_30d_mean_return_pct=mean_ret,
            similar_ipo_30d_max_return_pct=max_ret,
            similar_ipo_30d_min_return_pct=min_ret,
            similar_ipo_median_drawdown_pct=median_dd,
            similar_ipo_20_plus_rate_pct=rate_20,
            similar_ipo_30_plus_rate_pct=rate_30,
            similar_ipo_40_plus_rate_pct=rate_40,
            similar_ipo_50_plus_rate_pct=rate_50,
        )

    @classmethod
    def _calculate_distance(cls, t: Dict[str, Any], c: Dict[str, Any]) -> float:
        """
        Normalized weighted distance across structure, subscription, sector, valuation, and regime.
        """
        dist_sq = 0.0

        # Sector match (weight 1.5): 0 if match, 1 if different
        sec_dist = 0.0 if t.get("sector") == c.get("sector") else 1.0
        dist_sq += (sec_dist * 1.5) ** 2

        # Log Issue Size diff (weight 1.0)
        t_sz = max(10.0, float(t.get("issue_size_cr") or 500.0))
        c_sz = max(10.0, float(c.get("issue_size_cr") or 500.0))
        sz_dist = abs(math.log10(t_sz) - math.log10(c_sz))
        dist_sq += (sz_dist * 1.0) ** 2

        # QIB subscription strength diff (weight 1.2)
        t_qib = float(t.get("qib_subscription_x") or 10.0)
        c_qib = float(c.get("qib_subscription_x") or 10.0)
        qib_dist = abs(math.log10(max(0.1, t_qib)) - math.log10(max(0.1, c_qib)))
        dist_sq += (qib_dist * 1.2) ** 2

        # Fresh Issue % diff (weight 0.8)
        t_fresh = float(t.get("fresh_issue_pct") or 50.0) / 100.0
        c_fresh = float(c.get("fresh_issue_pct") or 50.0) / 100.0
        dist_sq += ((t_fresh - c_fresh) * 0.8) ** 2

        # Market Regime Match (weight 1.0)
        mkt_dist = 0.0 if t.get("market_regime") == c.get("market_regime") else 0.8
        dist_sq += (mkt_dist * 1.0) ** 2

        # Valuation PE diff (weight 0.7 if both exist)
        t_pe = t.get("pe_at_ipo")
        c_pe = c.get("pe_at_ipo")
        if t_pe and c_pe and t_pe > 0 and c_pe > 0:
            pe_dist = min(2.0, abs(math.log10(t_pe) - math.log10(c_pe)))
            dist_sq += (pe_dist * 0.7) ** 2

        return math.sqrt(dist_sq)

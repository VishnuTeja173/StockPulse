"""Stage 1 benchmark: Engine B (momentum) vs realized 30-day outcomes for 10 historical IPOs.

Shared by the API (`GET /api/ipo/momentum/benchmark`) and `scripts/run_momentum_benchmark_stage1.py`.
"""
from typing import Any, Dict, List

from services.momentum.benchmark_data import BENCHMARK_10_IPOS
from services.momentum.features_pre_listing import compute_pre_listing_features
from services.momentum.momentum_engine import IpoMomentumEngine
from services.momentum.outcome_layer import IpoOutcomeLayer
from services.momentum.similar_ipo_engine import SimilarIpoEngine

_FEATURE_KEYS = (
    "fresh_issue_cr", "ofs_cr", "promoter_holding_pct", "sub_total_x", "sub_qib_x", "sub_nii_x",
    "sub_retail_x", "pe_ipo", "peer_pe", "ev_ebitda_ipo", "peer_ev_ebitda", "rev_cagr", "pat_cagr",
    "roce", "fund_score", "gov_score", "risk_sc", "conf_sc", "vix", "sec_rel_strength",
)


def build_universe(raw_items=BENCHMARK_10_IPOS) -> List[Dict[str, Any]]:
    universe = []
    for raw in raw_items:
        outcomes = IpoOutcomeLayer.compute_from_daily_prices(
            record_id=raw["record_id"], company=raw["company"], issue_price=raw["issue_price"],
            listing_price=raw.get("listing_price"), daily_closes=raw["daily_closes"],
        )
        features = compute_pre_listing_features(
            record_id=raw["record_id"], company=raw["company"], decision_date=raw["decision_date"],
            sector=raw["sector"], industry=raw["industry"], issue_price=raw["issue_price"],
            issue_size_cr=raw["issue_size_cr"],
            mkt_regime=raw.get("mkt_regime", "NEUTRAL"), mkt_score=raw.get("mkt_score", 50.0),
            sec_regime=raw.get("sec_regime", "INLINE"), sec_score=raw.get("sec_score", 50.0),
            **{k: raw.get(k) for k in _FEATURE_KEYS},
        )
        IpoOutcomeLayer.audit_leakage_guard(list(features.to_dict().keys()))
        universe.append({"features": features.to_dict(), "features_obj": features,
                         "outcomes": outcomes.to_dict(), "outcomes_obj": outcomes})
    universe.sort(key=lambda x: x["features"]["decision_date"])
    return universe


def run_benchmark() -> Dict[str, Any]:
    universe = build_universe()
    evaluations = []
    for item in universe:
        f = item["features_obj"]
        similar = SimilarIpoEngine.compute_similarity(f.to_dict(), universe, top_k=3)
        assessment = IpoMomentumEngine.evaluate(f, similar)
        evaluations.append({"features": f.to_dict(), "momentum": assessment.to_dict(),
                            "outcomes": item["outcomes_obj"].to_dict(),
                            "similar": {"count": similar.number_of_similar_ipos,
                                        "median_30d_return_pct": similar.similar_ipo_30d_median_return_pct}})
    return {"total_evaluated": len(evaluations),
            "benchmark_cohort": "Stage 1: 10 Verified 2024 Indian Mainboard IPOs",
            "evaluations": evaluations}

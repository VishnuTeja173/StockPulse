# ──────────────────────────────────────────────────────────────────────
# Stage 1 Benchmark Runner: 10 Historical Indian Mainboard IPOs
# Evaluates Engine B (Momentum) vs Realized Outcomes and Engine A (Fundamentals)
# ──────────────────────────────────────────────────────────────────────

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')

from services.momentum.outcome_layer import IpoOutcomeLayer
from services.momentum.features_pre_listing import compute_pre_listing_features
from services.momentum.similar_ipo_engine import SimilarIpoEngine
from services.momentum.momentum_engine import IpoMomentumEngine
from services.momentum.benchmark_data import BENCHMARK_10_IPOS


def run_stage1_benchmark():
    print("=" * 80)
    print("STAGE 1 BENCHMARK: SHORT-TERM MOMENTUM ENGINE (ENGINE B) VS REALIZED OUTCOMES")
    print("Testing 10 Marquee 2024 Indian Mainboard IPOs")
    print("=" * 80)

    # 1. Precompute isolated outcomes for all 10 IPOs
    universe_items = []
    for raw in BENCHMARK_10_IPOS:
        outcomes = IpoOutcomeLayer.compute_from_daily_prices(
            record_id=raw["record_id"],
            company=raw["company"],
            issue_price=raw["issue_price"],
            listing_price=raw.get("listing_price"),
            daily_closes=raw["daily_closes"],
        )
        # Convert pre-listing features
        f = compute_pre_listing_features(
            record_id=raw["record_id"],
            company=raw["company"],
            decision_date=raw["decision_date"],
            sector=raw["sector"],
            industry=raw["industry"],
            issue_price=raw["issue_price"],
            issue_size_cr=raw["issue_size_cr"],
            fresh_issue_cr=raw.get("fresh_issue_cr"),
            ofs_cr=raw.get("ofs_cr"),
            promoter_holding_pct=raw.get("promoter_holding_pct"),
            sub_total_x=raw.get("sub_total_x"),
            sub_qib_x=raw.get("sub_qib_x"),
            sub_nii_x=raw.get("sub_nii_x"),
            sub_retail_x=raw.get("sub_retail_x"),
            pe_ipo=raw.get("pe_ipo"),
            peer_pe=raw.get("peer_pe"),
            ev_ebitda_ipo=raw.get("ev_ebitda_ipo"),
            peer_ev_ebitda=raw.get("peer_ev_ebitda"),
            rev_cagr=raw.get("rev_cagr"),
            pat_cagr=raw.get("pat_cagr"),
            roce=raw.get("roce"),
            fund_score=raw.get("fund_score"),
            gov_score=raw.get("gov_score"),
            risk_sc=raw.get("risk_sc"),
            conf_sc=raw.get("conf_sc"),
            mkt_regime=raw.get("mkt_regime", "NEUTRAL"),
            mkt_score=raw.get("mkt_score", 50.0),
            vix=raw.get("vix"),
            sec_regime=raw.get("sec_regime", "INLINE"),
            sec_score=raw.get("sec_score", 50.0),
            sec_rel_strength=raw.get("sec_rel_strength"),
        )
        # Verify zero leakage
        IpoOutcomeLayer.audit_leakage_guard(list(f.to_dict().keys()))

        universe_items.append({
            "features": f.to_dict(),
            "features_obj": f,
            "outcomes": outcomes.to_dict(),
            "outcomes_obj": outcomes,
        })

    # Sort universe strictly chronologically by decision date
    universe_items.sort(key=lambda x: x["features"]["decision_date"])

    results = []
    print("\nExecuting Point-in-Time Momentum Predictions:")
    for item in universe_items:
        f = item["features_obj"]
        out = item["outcomes_obj"]

        # Run Similar IPO Engine considering ONLY earlier-listed IPOs
        similar_summary = SimilarIpoEngine.compute_similarity(f.to_dict(), universe_items, top_k=3)

        # Run Engine B
        assessment = IpoMomentumEngine.evaluate(f, similar_summary)

        results.append({
            "company": f.company,
            "decision_date": f.decision_date,
            "sector": f.sector,
            "fund_score": f.fundamental_quality_score,
            "momentum_score": assessment.momentum_score,
            "sub_score": assessment.subscription_quality_score,
            "status": assessment.research_status,
            "lik_20": assessment.likelihood_30d_20_plus,
            "lik_30": assessment.likelihood_30d_30_plus,
            "lik_40": assessment.likelihood_30d_40_plus,
            "lik_50": assessment.likelihood_30d_50_plus,
            "realized_listing_gain": out.listing_day_return_pct,
            "realized_30d_return": out.return_30d_pct,
            "realized_max_gain_30d": out.maximum_gain_within_30d_pct,
            "realized_max_dd_30d": out.maximum_drawdown_within_30d_pct,
            "t20": out.target_30d_20_plus,
            "t30": out.target_30d_30_plus,
            "t40": out.target_30d_40_plus,
            "t50": out.target_30d_50_plus,
            "pos_factors": assessment.positive_factors,
            "neg_factors": assessment.negative_factors,
            "num_similar": similar_summary.number_of_similar_ipos,
            "similar_med_ret": similar_summary.similar_ipo_30d_median_return_pct,
        })

        print(f"  * Evaluated {f.company} ({f.decision_date}) -> Score: {assessment.momentum_score}/100 [{assessment.research_status}] | Realized 30D Return: {out.return_30d_pct}%")

    # 2. Print Summary Matrix
    print("\n" + "=" * 95)
    print(f"{'Company':<22} | {'Decision':<10} | {'Fund':<5} | {'Momen':<5} | {'Status':<18} | {'Pred >20%':<9} | {'Real 30D':<9} | {'Max Gain'}")
    print("-" * 95)
    for r in results:
        print(f"{r['company']:<22} | {r['decision_date']:<10} | {r['fund_score'] or 'N/A':<5} | {r['momentum_score']:<5} | {r['status']:<18} | {r['lik_20']:<9}% | {r['realized_30d_return']:<9}% | +{r['realized_max_gain_30d']}%")
    print("=" * 95)

    # 3. Validation Metrics on 30D Targets
    print("\nModel Discrimination & Backtest Hit Rates:")
    high_conviction = [r for r in results if r["momentum_score"] >= 65.0]
    cautious = [r for r in results if r["momentum_score"] < 65.0]

    hc_avg_ret = sum(r["realized_30d_return"] for r in high_conviction) / len(high_conviction) if high_conviction else 0
    c_avg_ret = sum(r["realized_30d_return"] for r in cautious) / len(cautious) if cautious else 0

    hc_hit_20 = sum(1 for r in high_conviction if r["t20"] == 1) / len(high_conviction) * 100 if high_conviction else 0
    c_hit_20 = sum(1 for r in cautious if r["t20"] == 1) / len(cautious) * 100 if cautious else 0

    print(f"  - High Momentum Cohort (Score >= 65, N={len(high_conviction)}):")
    print(f"      Average 30D Return:         +{hc_avg_ret:.2f}%")
    print(f"      Hit Rate for 30D > 20%:     {hc_hit_20:.1f}%")
    print(f"  - Cautious / Watch Cohort (Score < 65, N={len(cautious)}):")
    print(f"      Average 30D Return:         {c_avg_ret:+.2f}%")
    print(f"      Hit Rate for 30D > 20%:     {c_hit_20:.1f}%")

    print("\nSample Explainability Factors for Waaree Energies:")
    w = next(r for r in results if "Waaree" in r["company"])
    for p in w["pos_factors"]:
        print(f"  {p}")
    for n in w["neg_factors"]:
        print(f"  {n}")

    print("\nSample Explainability Factors for Hyundai Motor India:")
    h = next(r for r in results if "Hyundai" in r["company"])
    for p in h["pos_factors"]:
        print(f"  {p}")
    for n in h["neg_factors"]:
        print(f"  {n}")

    print("\n" + "=" * 80)
    print("STAGE 1 BENCHMARK COMPLETED SUCCESSFULLY")
    print("=" * 80)


if __name__ == "__main__":
    run_stage1_benchmark()

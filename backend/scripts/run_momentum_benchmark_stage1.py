# ──────────────────────────────────────────────────────────────────────
# Stage 1 Benchmark Runner: 10 Historical Indian Mainboard IPOs
# Evaluates Engine B (Momentum) vs Realized Outcomes and Engine A (Fundamentals)
# ──────────────────────────────────────────────────────────────────────

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')

from services.momentum.benchmark import run_benchmark


def run_stage1_benchmark():
    print("=" * 80)
    print("STAGE 1 BENCHMARK: SHORT-TERM MOMENTUM ENGINE (ENGINE B) VS REALIZED OUTCOMES")
    print("Testing 10 Marquee 2024 Indian Mainboard IPOs")
    print("=" * 80)

    report = run_benchmark()
    results = []
    print("\nExecuting Point-in-Time Momentum Predictions:")
    for ev in report["evaluations"]:
        f, m, out = ev["features"], ev["momentum"], ev["outcomes"]
        results.append({
            "company": f["company"],
            "decision_date": f["decision_date"],
            "fund_score": f.get("fundamental_quality_score"),
            "momentum_score": m["momentum_score"],
            "status": m["research_status"],
            "lik_20": m["likelihood_30d_20_plus"],
            "realized_30d_return": out["return_30d_pct"],
            "realized_max_gain_30d": out["maximum_gain_within_30d_pct"],
            "t20": out["target_30d_20_plus"],
            "pos_factors": m.get("positive_factors", []),
            "neg_factors": m.get("negative_factors", []),
        })
        print(f"  * Evaluated {f['company']} ({f['decision_date']}) -> Score: {m['momentum_score']}/100 "
              f"[{m['research_status']}] | Realized 30D Return: {out['return_30d_pct']}%")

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

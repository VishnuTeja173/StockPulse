# ──────────────────────────────────────────────────────────────────────
# Unit Tests for Short-Term Momentum Engine (Engine B) & Outcome Layer
# ──────────────────────────────────────────────────────────────────────

import pytest
from services.momentum.outcome_layer import IpoOutcomeLayer, OutcomeMetrics
from services.momentum.market_regime import compute_market_regime, compute_sector_regime
from services.momentum.features_pre_listing import compute_pre_listing_features, PreListingFeatures
from services.momentum.similar_ipo_engine import SimilarIpoEngine
from services.momentum.momentum_engine import IpoMomentumEngine
from services.momentum.benchmark_data import BENCHMARK_10_IPOS


def test_outcome_layer_calculation():
    """Verify continuous returns and binary classification targets."""
    daily_closes = [
        110.0, 115.0, 120.0, 122.0, 125.0, 128.0, 130.0, 132.0, 135.0, 140.0,
        142.0, 145.0, 148.0, 150.0, 152.0, 155.0, 158.0, 160.0, 162.0, 165.0,
        168.0, 170.0, 172.0, 175.0, 178.0, 180.0, 182.0, 185.0, 188.0, 190.0
    ]
    outcomes = IpoOutcomeLayer.compute_from_daily_prices(
        record_id="TEST_001",
        company="Test Corp",
        issue_price=100.0,
        listing_price=110.0,
        daily_closes=daily_closes,
    )

    assert outcomes.listing_day_return_pct == 10.0
    assert outcomes.return_5d_pct == 25.0    # (125 - 100) / 100 = 25%
    assert outcomes.return_10d_pct == 40.0   # (140 - 100) / 100 = 40%
    assert outcomes.return_20d_pct == 65.0   # (165 - 100) / 100 = 65%
    assert outcomes.return_30d_pct == 90.0   # (190 - 100) / 100 = 90%
    assert outcomes.maximum_gain_within_30d_pct == 90.0
    assert outcomes.days_to_maximum_gain == 30

    # Binary targets for +90% return: all should be 1
    assert outcomes.target_30d_20_plus == 1
    assert outcomes.target_30d_30_plus == 1
    assert outcomes.target_30d_40_plus == 1
    assert outcomes.target_30d_50_plus == 1


def test_outcome_layer_leakage_guard():
    """Verify that forbidden outcome keys trigger an assertion error if leaked into features."""
    safe_features = ["issue_price", "qib_subscription_x", "revenue_cagr", "market_regime"]
    assert IpoOutcomeLayer.audit_leakage_guard(safe_features) is True

    leaky_features = ["issue_price", "return_30d_pct", "qib_subscription_x"]
    with pytest.raises(AssertionError) as exc_info:
        IpoOutcomeLayer.audit_leakage_guard(leaky_features)
    assert "CRITICAL INFORMATION LEAKAGE" in str(exc_info.value)


def test_market_and_sector_regime():
    """Verify deterministic regime classifications."""
    # Strong regime
    strong = compute_market_regime(
        decision_date="2024-09-01",
        nifty_1d=0.5, nifty_5d=2.1, nifty_20d=4.5, nifty_60d=8.0,
        india_vix=12.5, market_dd=-1.2
    )
    assert strong.market_regime in ("STRONG", "POSITIVE")
    assert strong.regime_score > 70.0

    # Stressed regime
    stressed = compute_market_regime(
        decision_date="2024-10-01",
        nifty_1d=-1.5, nifty_5d=-3.8, nifty_20d=-5.5, nifty_60d=-2.0,
        india_vix=23.5, market_dd=-9.0
    )
    assert stressed.market_regime == "STRESSED"
    assert stressed.regime_score < 30.0

    # Sector outperformance
    sec = compute_sector_regime(
        sector="Technology",
        sector_5d=3.5, sector_20d=7.0, sector_60d=12.0, nifty_20d=2.0
    )
    assert sec.sector_relative_strength_20d == 5.0
    assert sec.sector_market_outperformance is True
    assert sec.sector_regime in ("LEADING", "OUTPERFORMING")


def test_pre_listing_features_null_preservation():
    """Verify that negative earnings or missing figures yield NULL without zero-coercion."""
    f = compute_pre_listing_features(
        record_id="IPO2024_049",
        company="Ola Electric",
        decision_date="2024-08-09",
        sector="Automobiles",
        industry="EVs",
        issue_price=76.0,
        issue_size_cr=6145.0,
        fresh_issue_cr=5500.0,
        sub_total_x=4.27,
        sub_qib_x=5.31,
        sub_retail_x=3.92,
        pe_ipo=None,       # Loss-making
        peer_pe=32.0,
        rev_cagr=266.0,
        pat_cagr=None,     # Loss-making
    )
    assert f.pe_at_ipo is None
    assert f.peg_ratio is None
    assert f.pe_premium_discount_pct is None
    assert f.fresh_issue_pct == 89.5
    assert f.qib_to_retail_ratio == 1.35


def test_similar_ipo_engine_point_in_time():
    """Verify that similar IPO engine strictly rejects future or same-day candidates."""
    history = []
    for item in BENCHMARK_10_IPOS:
        out = IpoOutcomeLayer.compute_from_daily_prices(
            record_id=item["record_id"],
            company=item["company"],
            issue_price=item["issue_price"],
            listing_price=item["listing_price"],
            daily_closes=item["daily_closes"],
        )
        history.append({
            "features": item,
            "outcomes": out.to_dict()
        })

    # Target: Waaree Energies (listed 2024-10-28)
    waaree_data = next(i for i in BENCHMARK_10_IPOS if i["record_id"] == "IPO2024_026")
    similar_summary = SimilarIpoEngine.compute_similarity(waaree_data, history, top_k=3)

    assert similar_summary.number_of_similar_ipos > 0
    # Every similar IPO MUST have a decision/listing date strictly earlier than 2024-10-28
    for match in similar_summary.similar_ipos:
        assert match["listing_date"] < "2024-10-28"
        assert match["record_id"] != "IPO2024_026"


def test_momentum_engine_evaluation():
    """Verify independent Momentum Score, component sub-scores, and explainability factors."""
    f = compute_pre_listing_features(
        record_id="IPO2024_026",
        company="Waaree Energies",
        decision_date="2024-10-28",
        sector="Technology",
        industry="Solar PV",
        issue_price=1503.0,
        issue_size_cr=4321.44,
        fresh_issue_cr=3600.0,
        ofs_cr=721.44,
        sub_total_x=76.34,
        sub_qib_x=208.63,
        sub_nii_x=62.48,
        sub_retail_x=10.79,
        pe_ipo=33.8,
        peer_pe=45.2,
        rev_cagr=99.8,
        pat_cagr=300.0,
        roce=34.2,
        fund_score=85.5,
        gov_score=92.0,
        mkt_regime="POSITIVE",
        mkt_score=68.0,
        sec_regime="LEADING",
        sec_score=85.0,
    )
    assessment = IpoMomentumEngine.evaluate(f)

    assert assessment.momentum_score >= 70.0
    assert assessment.research_status in ("STRONG MOMENTUM PATTERN", "MOMENTUM PATTERN")
    assert assessment.likelihood_30d_20_plus > 70.0
    assert assessment.subscription_quality_score >= 80.0
    assert any("institutional QIB participation" in p for p in assessment.positive_factors)
    assert any("valuation discount" in p for p in assessment.positive_factors)

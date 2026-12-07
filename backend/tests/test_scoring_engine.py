# ──────────────────────────────────────────────────────────────────────
# Comprehensive Unit Tests – IPO Scoring Engine
# Tests all 10 independent scores, formulas, bands, overrides, and edge cases
# ──────────────────────────────────────────────────────────────────────

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import pytest
from services.scoring.base import (
    normalize_descending_bands,
    normalize_ascending_bands,
    calculate_weighted_score,
    get_scoring_config
)
from services.scoring.growth import calculate_growth_score, calculate_growth_consistency_score
from services.scoring.profitability import calculate_profitability_score
from services.scoring.cashflow import calculate_cash_flow_score
from services.scoring.balance_sheet import calculate_balance_sheet_score
from services.scoring.business_quality import calculate_business_quality_score, calculate_moat_score
from services.scoring.governance import calculate_governance_score
from services.scoring.valuation import calculate_valuation_score
from services.scoring.ipo_quality import calculate_ipo_quality_score
from services.scoring.risk import calculate_risk_score
from services.scoring.confidence import calculate_confidence_score
from services.scoring.final_score import compute_all_ipo_scores, classify_research_status, calculate_stability_score


class TestBaseNormalization:
    def test_descending_bands(self):
        bands = [[30.0, 100], [25.0, 90], [20.0, 80], [0.0, 25], [-9999.0, 0]]
        assert normalize_descending_bands(35.0, bands) == 100.0
        assert normalize_descending_bands(30.0, bands) == 100.0
        assert normalize_descending_bands(24.99, bands) == 80.0
        assert normalize_descending_bands(0.0, bands) == 25.0
        assert normalize_descending_bands(-5.0, bands) == 0.0
        assert normalize_descending_bands(None, bands) is None

    def test_ascending_bands(self):
        bands = [[0.20, 100], [0.40, 90], [1.00, 65], [2.00, 25], [9999.0, 0]]
        assert normalize_ascending_bands(0.15, bands) == 100.0
        assert normalize_ascending_bands(0.20, bands) == 100.0
        assert normalize_ascending_bands(0.35, bands) == 90.0
        assert normalize_ascending_bands(1.50, bands) == 25.0
        assert normalize_ascending_bands(3.50, bands) == 0.0
        assert normalize_ascending_bands(None, bands) is None

    def test_weighted_score_with_missing_redistribution(self):
        # When all present:
        components = {
            "a": (100.0, 0.5),
            "b": (50.0, 0.5),
        }
        score, breakdown, missing = calculate_weighted_score(components)
        assert score == 75.0
        assert len(missing) == 0

        # When one is None: weight redistributes 100% to 'a'
        components_missing = {
            "a": (100.0, 0.5),
            "b": (None, 0.5),
        }
        score, breakdown, missing = calculate_weighted_score(components_missing)
        assert score == 100.0
        assert missing == ["b"]


class TestGrowthScore:
    def test_high_growth(self):
        res = calculate_growth_score(
            revenue_cagr_3y=32.0,
            pat_cagr_3y=36.0,
            eps_cagr_3y=32.0,
            latest_rev_yoy=25.0,
            latest_pat_yoy=30.0,
            revenue_growth_history=[20.0, 25.0, 30.0],
            pat_growth_history=[22.0, 28.0, 35.0],
        )
        assert res["score"] >= 90.0
        assert any("Revenue CAGR" in p for p in res["positive_factors"])

    def test_negative_growth(self):
        res = calculate_growth_score(
            revenue_cagr_3y=-5.0,
            pat_cagr_3y=-15.0,
            eps_cagr_3y=-10.0,
            latest_rev_yoy=-8.0,
            latest_pat_yoy=-20.0,
            revenue_growth_history=[-2.0, -5.0, -8.0],
            pat_growth_history=[-10.0, -15.0, -20.0],
        )
        assert res["score"] <= 20.0
        assert any("Negative" in n for n in res["negative_factors"])

    def test_growth_consistency(self):
        cfg = get_scoring_config()
        # All positive
        score, meta = calculate_growth_consistency_score([10, 15, 20], [12, 18, 22], cfg)
        assert score == 100.0
        # Inconsistent
        score2, meta2 = calculate_growth_consistency_score([10, -5, -2], [-10, 5, -8], cfg)
        assert score2 < 50.0


class TestProfitabilityScore:
    def test_strong_profitability(self):
        res = calculate_profitability_score(
            roce=28.0,
            roe=26.0,
            ebitda_margin=26.0,
            pat_margin=19.0,
            margin_history=[24.0, 25.0, 26.0],
            debt_to_equity=0.2,
        )
        assert res["score"] >= 95.0

    def test_roe_leverage_penalty(self):
        # Same high ROE (25%), but achieved with extreme leverage (D/E = 2.5)
        res_high_debt = calculate_profitability_score(
            roce=15.0,
            roe=25.0,
            ebitda_margin=18.0,
            pat_margin=10.0,
            margin_history=[18.0, 18.0],
            debt_to_equity=2.5,
        )
        assert any("discounted due to extreme leverage" in w for w in res_high_debt["warnings"])

    def test_negative_equity_handling(self):
        # Negative net worth: ROE is N/A
        res = calculate_profitability_score(
            roce=12.0,
            roe=-50.0,
            ebitda_margin=15.0,
            pat_margin=5.0,
            margin_history=[15.0],
            equity=-100.0,
        )
        assert any("Negative net worth" in w for w in res["warnings"])
        assert "roe" in res["missing_metrics"]


class TestCashFlowScore:
    def test_healthy_cfo_conversion(self):
        res = calculate_cash_flow_score(
            cfo_to_pat_avg=105.0,
            fcf_history=[50, 60, 80],
            cfo_history=[80, 100, 130],
            pat_history=[70, 90, 120],
            latest_cfo=130.0,
            latest_pat=120.0,
            latest_fcf=80.0,
            receivable_days=50.0,
            cash_conversion_cycle=40.0,
        )
        assert res["score"] >= 90.0

    def test_divergence_warning(self):
        # PAT positive but CFO negative
        res = calculate_cash_flow_score(
            cfo_to_pat_avg=-20.0,
            fcf_history=[-50, -40],
            cfo_history=[-20, -30],
            pat_history=[50, 70],
            latest_cfo=-30.0,
            latest_pat=70.0,
            latest_fcf=-60.0,
        )
        assert any("not converting into operating cash flow" in w for w in res["warnings"])

    def test_expansion_capex_recognition(self):
        # Negative FCF due to heavy productive capex with strong revenue growth
        res = calculate_cash_flow_score(
            cfo_to_pat_avg=85.0,
            fcf_history=[-20, -10],
            cfo_history=[50, 70],
            pat_history=[40, 60],
            latest_cfo=70.0,
            latest_pat=60.0,
            latest_fcf=-30.0,
            revenue_growth_yoy=25.0,
            capex_to_revenue=20.0,
        )
        assert res["is_growth_capex"] is True
        assert any("Productive growth capex" in p for p in res["positive_factors"])


class TestBalanceSheetScore:
    def test_debt_free_company(self):
        res = calculate_balance_sheet_score(
            debt_to_equity=0.05,
            net_debt_to_ebitda=-0.5,
            interest_coverage=999.0,
            current_ratio=2.2,
            debt_history=[10, 5, 2],
        )
        assert res["score"] >= 95.0

    def test_financial_sector_exemption(self):
        # Bank with 8.0 D/E should NOT be severely penalized
        res = calculate_balance_sheet_score(
            debt_to_equity=8.0,
            net_debt_to_ebitda=None,
            interest_coverage=2.5,
            current_ratio=1.2,
            debt_history=[8000, 8500],
            is_financial_sector=True,
        )
        assert res["score"] >= 65.0


class TestGovernanceScore:
    def test_zero_pledge_clean(self):
        res = calculate_governance_score(
            promoter_holding=65.0,
            promoter_pledge_pct=0.0,
            related_party_tx_pct_revenue=1.0,
        )
        assert res["score"] >= 90.0

    def test_severe_pledge_warning(self):
        res = calculate_governance_score(
            promoter_holding=55.0,
            promoter_pledge_pct=35.0,
        )
        assert res["is_severe_pledge"] is True
        assert any("Severe promoter pledge" in w for w in res["warnings"])

    def test_auditor_qualification_penalty(self):
        res = calculate_governance_score(
            promoter_holding=60.0,
            promoter_pledge_pct=0.0,
            auditor_qualification=True,
        )
        assert any("qualification" in w for w in res["warnings"])


class TestValuationScore:
    def test_discount_to_peers(self):
        res = calculate_valuation_score(
            pe_ratio=25.0,
            ev_ebitda=14.0,
            price_to_book=3.0,
            peer_median_pe=35.0,  # trading at ~28% discount
            peer_median_ev_ebitda=20.0,
            eps_growth_historical=28.0,
        )
        assert res["score"] >= 80.0
        assert res["peg_ratio"] < 1.0

    def test_negative_pat_pe_na(self):
        # Loss making startup: P/E is N/A, EV/Sales and other metrics used
        res = calculate_valuation_score(
            pe_ratio=None,
            ev_ebitda=None,
            price_to_book=2.0,
            pat=-50.0,
            ebitda=-10.0,
            price_to_sales=4.0,
        )
        assert any("loss-making" in w for w in res["warnings"])


class TestRiskScoreAndOverrides:
    def test_critical_pledge_override(self):
        res = calculate_risk_score(
            debt_to_equity=0.5,
            promoter_pledge_pct=60.0,  # > 50% critical override!
        )
        assert res["is_critical_override"] is True
        assert any("Severe Promoter Pledge" in r for r in res["critical_override_reasons"])

    def test_critical_leverage_override(self):
        res = calculate_risk_score(
            debt_to_equity=3.8,  # > 3.0 critical override!
        )
        assert res["is_critical_override"] is True

    def test_critical_cfo_override(self):
        res = calculate_risk_score(
            consecutive_negative_cfo_count=3,
        )
        assert res["is_critical_override"] is True


class TestConfidenceScore:
    def test_high_confidence(self):
        res = calculate_confidence_score(
            years_financial_history=5,
            has_5y_history=True,
            is_audited=True,
            has_cash_flow_history=True,
            has_shareholding_history=True,
            has_peer_data=True,
            post_listing_quarters_count=6,
        )
        assert res["score"] >= 85.0
        assert res["is_insufficient_data"] is False

    def test_insufficient_data(self):
        res = calculate_confidence_score(
            years_financial_history=1,
            has_5y_history=False,
            is_audited=False,
            has_cash_flow_history=False,
            has_shareholding_history=False,
            has_peer_data=False,
            post_listing_quarters_count=0,
        )
        assert res["score"] < 40.0
        assert res["is_insufficient_data"] is True


class TestMasterScoringPipeline:
    def test_section_41_example_company(self):
        """
        Tests the exact company parameters from Section 41 of the specification.
        """
        res = compute_all_ipo_scores(
            sector="Technology",
            revenue_cagr_3y=28.0,
            pat_cagr_3y=35.0,
            eps_cagr_3y=31.0,
            latest_rev_yoy=25.0,
            latest_pat_yoy=30.0,
            roce=26.0,
            roe=24.0,
            ebitda_margin=22.0,
            pat_margin=14.0,
            cfo_to_pat_avg=94.0,
            latest_cfo=150.0,
            latest_pat=160.0,
            latest_fcf=110.0,
            debt_to_equity=0.18,
            interest_coverage=12.0,
            pe_ratio=32.0,
            peer_median_pe=28.0,
            top_5_customer_pct=42.0,
            promoter_pledge_pct=0.0,
            promoter_holding=65.0,
        )

        scores = res["scores"]
        assert 0 <= scores["final_research_score"] <= 100
        assert 0 <= scores["fundamental_quality_score"] <= 100
        assert 0 <= scores["growth_score"] <= 100
        assert 0 <= scores["profitability_score"] <= 100
        assert 0 <= scores["cash_flow_score"] <= 100
        assert 0 <= scores["balance_sheet_score"] <= 100
        assert 0 <= scores["business_quality_score"] <= 100
        assert 0 <= scores["governance_score"] <= 100
        assert 0 <= scores["valuation_score"] <= 100
        assert 0 <= scores["ipo_quality_score"] <= 100
        assert 0 <= scores["risk_score"] <= 100
        assert 0 <= scores["confidence_score"] <= 100
        assert 0 <= scores["investment_setup_score"] <= 100
        assert res["research_status"] in ("STRONG RESEARCH CANDIDATE", "RESEARCH CANDIDATE")
        assert len(res["explanations"]["positive_factors"]) > 0

    def test_status_classification(self):
        cfg = get_scoring_config()
        # High score, low risk, high confidence -> STRONG RESEARCH CANDIDATE
        assert classify_research_status(88.0, 20.0, 75.0, False, cfg) == "STRONG RESEARCH CANDIDATE"
        # Overridden
        assert classify_research_status(95.0, 10.0, 90.0, True, cfg) == "HIGH RISK"
        # Insufficient data
        assert classify_research_status(85.0, 20.0, 35.0, False, cfg) == "INSUFFICIENT DATA"

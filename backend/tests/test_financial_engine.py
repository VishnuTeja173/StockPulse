# ──────────────────────────────────────────────────────────────────────
# Unit Tests – Financial Engine
# Tests every financial formula including edge cases.
# Run with: pytest tests/test_financial_engine.py -v
# ──────────────────────────────────────────────────────────────────────

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import pytest
from services.financial_engine import *


# ═══════════════════════════════════════════════════════════════════════
#  GROWTH TESTS
# ═══════════════════════════════════════════════════════════════════════

class TestYoYGrowth:
    def test_positive_growth(self):
        assert yoy_growth(130, 100) == pytest.approx(30.0)

    def test_negative_growth(self):
        assert yoy_growth(80, 100) == pytest.approx(-20.0)

    def test_zero_previous(self):
        assert yoy_growth(100, 0) is None

    def test_none_values(self):
        assert yoy_growth(None, 100) is None
        assert yoy_growth(100, None) is None

    def test_negative_to_positive(self):
        """Revenue going from -50 to 100 should use |previous|."""
        result = yoy_growth(100, -50)
        assert result == pytest.approx(300.0)

    def test_both_negative(self):
        """Loss narrowing from -100 to -50."""
        result = yoy_growth(-50, -100)
        assert result == pytest.approx(50.0)


class TestCAGR:
    def test_basic_cagr(self):
        """100 growing to 200 over 3 years ≈ 26%."""
        result = cagr(100, 200, 3)
        assert result == pytest.approx(25.99, abs=0.1)

    def test_flat(self):
        assert cagr(100, 100, 3) == pytest.approx(0.0)

    def test_decline(self):
        """Declining values should still return a negative CAGR."""
        result = cagr(200, 100, 3)
        assert result is not None
        assert result < 0

    def test_zero_start(self):
        assert cagr(0, 100, 3) is None

    def test_negative_start(self):
        assert cagr(-100, 200, 3) is None

    def test_negative_end(self):
        assert cagr(100, -50, 3) is None

    def test_zero_years(self):
        assert cagr(100, 200, 0) is None

    def test_one_year(self):
        result = cagr(100, 150, 1)
        assert result == pytest.approx(50.0)


class TestGrowthConsistency:
    def test_all_growing(self):
        assert growth_consistency([100, 120, 150, 180]) == pytest.approx(100.0)

    def test_one_decline(self):
        assert growth_consistency([100, 120, 110, 180]) == pytest.approx(66.67, abs=0.1)

    def test_all_declining(self):
        assert growth_consistency([180, 150, 120, 100]) == pytest.approx(0.0)

    def test_too_few_values(self):
        assert growth_consistency([100]) is None
        assert growth_consistency([]) is None

    def test_with_nones(self):
        assert growth_consistency([100, None, 120, 150]) == pytest.approx(100.0)


# ═══════════════════════════════════════════════════════════════════════
#  PROFITABILITY TESTS
# ═══════════════════════════════════════════════════════════════════════

class TestGrossMargin:
    def test_basic(self):
        assert gross_margin(1000, 600) == pytest.approx(40.0)

    def test_zero_revenue(self):
        assert gross_margin(0, 600) is None

    def test_none_input(self):
        assert gross_margin(None, 600) is None


class TestEbitdaMargin:
    def test_basic(self):
        assert ebitda_margin(250, 1000) == pytest.approx(25.0)

    def test_negative_ebitda(self):
        result = ebitda_margin(-50, 1000)
        assert result == pytest.approx(-5.0)


class TestROE:
    def test_basic(self):
        assert roe(100, 500) == pytest.approx(20.0)

    def test_negative_equity(self):
        """ROE is meaningless with negative equity."""
        assert roe(100, -500) is None

    def test_zero_equity(self):
        assert roe(100, 0) is None

    def test_loss_making(self):
        """Negative PAT with positive equity is valid (negative ROE)."""
        result = roe(-50, 500)
        assert result == pytest.approx(-10.0)


class TestROCE:
    def test_basic(self):
        """EBIT=200, Assets=2000, Current Liabilities=500 → CE=1500 → ROCE=13.33%"""
        result = roce(200, 2000, 500)
        assert result == pytest.approx(13.33, abs=0.1)

    def test_negative_capital_employed(self):
        """Current liabilities > total assets → meaningless."""
        assert roce(200, 500, 600) is None


class TestROA:
    def test_basic(self):
        assert roa(100, 2000) == pytest.approx(5.0)

    def test_zero_assets(self):
        assert roa(100, 0) is None


# ═══════════════════════════════════════════════════════════════════════
#  BALANCE SHEET TESTS
# ═══════════════════════════════════════════════════════════════════════

class TestDebtToEquity:
    def test_low_debt(self):
        assert debt_to_equity(100, 500) == pytest.approx(0.2)

    def test_high_debt(self):
        assert debt_to_equity(1000, 500) == pytest.approx(2.0)

    def test_zero_debt(self):
        assert debt_to_equity(0, 500) == pytest.approx(0.0)

    def test_zero_equity(self):
        assert debt_to_equity(500, 0) is None

    def test_negative_equity(self):
        assert debt_to_equity(500, -100) is None


class TestInterestCoverage:
    def test_strong_coverage(self):
        assert interest_coverage(500, 50) == pytest.approx(10.0)

    def test_weak_coverage(self):
        assert interest_coverage(50, 50) == pytest.approx(1.0)

    def test_debt_free(self):
        """Zero finance cost means company is debt-free."""
        assert interest_coverage(500, 0) is None


class TestCurrentRatio:
    def test_healthy(self):
        assert current_ratio(300, 150) == pytest.approx(2.0)

    def test_weak(self):
        assert current_ratio(100, 150) == pytest.approx(0.67, abs=0.01)


class TestQuickRatio:
    def test_basic(self):
        """CA=300, Inv=100, CL=150 → QR = 200/150 = 1.33"""
        assert quick_ratio(300, 100, 150) == pytest.approx(1.33, abs=0.01)

    def test_no_inventory(self):
        assert quick_ratio(300, None, 150) == pytest.approx(2.0)


# ═══════════════════════════════════════════════════════════════════════
#  CASH FLOW TESTS
# ═══════════════════════════════════════════════════════════════════════

class TestCFOtoPAT:
    def test_healthy(self):
        assert cfo_to_pat(95, 100) == pytest.approx(0.95)

    def test_warning(self):
        assert cfo_to_pat(40, 100) == pytest.approx(0.40)

    def test_negative_pat(self):
        """Meaningless when PAT is negative."""
        assert cfo_to_pat(50, -100) is None

    def test_cfo_exceeds_pat(self):
        """CFO > PAT is a great sign."""
        assert cfo_to_pat(120, 100) == pytest.approx(1.2)


class TestFreeCashFlow:
    def test_positive_fcf(self):
        assert free_cash_flow(200, 100) == pytest.approx(100)

    def test_negative_fcf(self):
        assert free_cash_flow(100, 200) == pytest.approx(-100)

    def test_negative_capex_input(self):
        """Capex stored as negative should still work (abs used)."""
        assert free_cash_flow(200, -100) == pytest.approx(100)


class TestFCFMargin:
    def test_basic(self):
        assert fcf_margin(100, 1000) == pytest.approx(10.0)

    def test_negative_fcf(self):
        assert fcf_margin(-50, 1000) == pytest.approx(-5.0)


class TestCapexToRevenue:
    def test_basic(self):
        assert capex_to_revenue(200, 1000) == pytest.approx(20.0)

    def test_negative_capex(self):
        assert capex_to_revenue(-200, 1000) == pytest.approx(20.0)


# ═══════════════════════════════════════════════════════════════════════
#  WORKING CAPITAL TESTS
# ═══════════════════════════════════════════════════════════════════════

class TestReceivableDays:
    def test_basic(self):
        """Receivables=200, Revenue=1000 → 200/1000*365 = 73 days"""
        assert receivable_days(200, 1000) == pytest.approx(73.0)

    def test_zero_revenue(self):
        assert receivable_days(200, 0) is None


class TestInventoryDays:
    def test_basic(self):
        assert inventory_days(100, 500) == pytest.approx(73.0)


class TestCashConversionCycle:
    def test_basic(self):
        assert cash_conversion_cycle(73, 73, 60) == pytest.approx(86.0)

    def test_negative_cycle(self):
        """Company gets paid before paying suppliers."""
        assert cash_conversion_cycle(30, 20, 80) == pytest.approx(-30.0)


# ═══════════════════════════════════════════════════════════════════════
#  VALUATION TESTS
# ═══════════════════════════════════════════════════════════════════════

class TestPERatio:
    def test_basic(self):
        assert pe_ratio(500, 25) == pytest.approx(20.0)

    def test_negative_eps(self):
        """P/E is meaningless for loss-making companies."""
        assert pe_ratio(500, -25) is None

    def test_zero_eps(self):
        assert pe_ratio(500, 0) is None


class TestEVtoEBITDA:
    def test_basic(self):
        """MCap=10000, Debt=2000, Cash=500, EBITDA=1000 → EV=11500 → 11.5x"""
        assert ev_to_ebitda(10000, 2000, 500, 1000) == pytest.approx(11.5)

    def test_negative_ebitda(self):
        assert ev_to_ebitda(10000, 2000, 500, -100) is None

    def test_no_debt(self):
        assert ev_to_ebitda(10000, None, None, 1000) == pytest.approx(10.0)


class TestPriceToSales:
    def test_basic(self):
        assert price_to_sales(5000, 2000) == pytest.approx(2.5)

    def test_zero_revenue(self):
        assert price_to_sales(5000, 0) is None


# ═══════════════════════════════════════════════════════════════════════
#  AGGREGATE CALCULATION TEST
# ═══════════════════════════════════════════════════════════════════════

class TestCalculateAllRatios:
    def test_full_calculation(self):
        """Test that calculate_all_ratios returns all expected keys."""
        income = {
            "revenue": 1000, "cost_of_revenue": 600, "ebitda": 250,
            "ebit": 200, "finance_cost": 50, "pat": 120, "eps": 12,
        }
        balance = {
            "total_assets": 2000, "current_assets": 800, "cash_and_equivalents": 200,
            "receivables": 250, "inventory": 150, "current_liabilities": 400,
            "total_debt": 500, "equity": 1200,
        }
        cashflow = {"cfo": 150, "capex": 80}
        prev_income = {"revenue": 800, "ebitda": 200, "pat": 100, "eps": 10}

        result = calculate_all_ratios(
            income, balance, cashflow, prev_income, price=240, market_cap=2400
        )

        # Check that all keys exist
        expected_keys = [
            "gross_margin", "ebitda_margin", "ebit_margin", "pat_margin",
            "roe", "roce", "roa",
            "debt_to_equity", "interest_coverage", "current_ratio", "quick_ratio",
            "cfo_to_pat", "fcf", "fcf_margin", "capex_to_revenue",
            "receivable_days", "inventory_days", "cash_conversion_cycle",
            "revenue_yoy", "pat_yoy", "pe_ratio", "ev_to_ebitda",
        ]
        for key in expected_keys:
            assert key in result, f"Missing key: {key}"

        # Spot-check values
        assert result["gross_margin"] == pytest.approx(40.0)
        assert result["ebitda_margin"] == pytest.approx(25.0)
        assert result["revenue_yoy"] == pytest.approx(25.0)
        assert result["pat_yoy"] == pytest.approx(20.0)
        assert result["pe_ratio"] == pytest.approx(20.0)
        assert result["debt_to_equity"] == pytest.approx(0.417, abs=0.01)
        assert result["fcf"] == pytest.approx(70.0)

    def test_with_none_values(self):
        """Should gracefully handle missing data."""
        result = calculate_all_ratios(
            income={"revenue": None, "pat": None, "eps": None},
            balance={}, cashflow={},
        )
        assert result["gross_margin"] is None
        assert result["roe"] is None
        assert result["pe_ratio"] is None

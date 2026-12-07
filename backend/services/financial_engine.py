# ──────────────────────────────────────────────────────────────────────
# Financial Engine – Deterministic Financial Calculations
#
# All formulas are documented with docstrings. No AI/LLM involvement.
# Every function handles edge cases (division by zero, None values).
# ──────────────────────────────────────────────────────────────────────

from typing import Optional, List, Dict, Any
import math


# ═══════════════════════════════════════════════════════════════════════
#  GROWTH CALCULATIONS
# ═══════════════════════════════════════════════════════════════════════

def yoy_growth(current: Optional[float], previous: Optional[float]) -> Optional[float]:
    """
    Year-over-Year growth rate.

    Formula: ((Current - Previous) / |Previous|) × 100

    Returns None if either value is None or previous is zero.
    Uses absolute value of previous to handle negative-to-positive transitions.
    """
    if current is None or previous is None or previous == 0:
        return None
    return ((current - previous) / abs(previous)) * 100


def cagr(start_value: Optional[float], end_value: Optional[float], years: int) -> Optional[float]:
    """
    Compound Annual Growth Rate.

    Formula: (End_Value / Start_Value)^(1/Years) - 1

    Returns None if:
      - Either value is None
      - Start value is zero or negative
      - End value is negative
      - Years is zero or negative
    Returns the result as a percentage.
    """
    if start_value is None or end_value is None:
        return None
    if start_value <= 0 or end_value < 0 or years <= 0:
        return None
    return ((end_value / start_value) ** (1 / years) - 1) * 100


def growth_consistency(values: List[Optional[float]]) -> Optional[float]:
    """
    Measures how consistently a metric has grown over a series of periods.

    Returns the percentage of periods where growth was positive.
    E.g., if revenue grew in 3 out of 4 periods, consistency = 75%.

    Requires at least 2 non-None values.
    """
    clean = [v for v in values if v is not None]
    if len(clean) < 2:
        return None
    positive_growth_count = sum(1 for i in range(1, len(clean)) if clean[i] > clean[i - 1])
    total_periods = len(clean) - 1
    return (positive_growth_count / total_periods) * 100


# ═══════════════════════════════════════════════════════════════════════
#  PROFITABILITY CALCULATIONS
# ═══════════════════════════════════════════════════════════════════════

def gross_margin(revenue: Optional[float], cost_of_revenue: Optional[float]) -> Optional[float]:
    """
    Gross Margin = ((Revenue - COGS) / Revenue) × 100
    """
    if revenue is None or cost_of_revenue is None or revenue == 0:
        return None
    return ((revenue - cost_of_revenue) / revenue) * 100


def ebitda_margin(ebitda: Optional[float], revenue: Optional[float]) -> Optional[float]:
    """
    EBITDA Margin = (EBITDA / Revenue) × 100
    """
    if ebitda is None or revenue is None or revenue == 0:
        return None
    return (ebitda / revenue) * 100


def ebit_margin(ebit: Optional[float], revenue: Optional[float]) -> Optional[float]:
    """
    EBIT Margin = (EBIT / Revenue) × 100
    """
    if ebit is None or revenue is None or revenue == 0:
        return None
    return (ebit / revenue) * 100


def pat_margin(pat: Optional[float], revenue: Optional[float]) -> Optional[float]:
    """
    PAT Margin (Net Profit Margin) = (PAT / Revenue) × 100
    """
    if pat is None or revenue is None or revenue == 0:
        return None
    return (pat / revenue) * 100


def roe(pat: Optional[float], equity: Optional[float]) -> Optional[float]:
    """
    Return on Equity = (PAT / Shareholders' Equity) × 100

    Note: Returns None if equity is zero or negative (meaningless ROE).
    """
    if pat is None or equity is None or equity <= 0:
        return None
    return (pat / equity) * 100


def roce(ebit: Optional[float], total_assets: Optional[float],
         current_liabilities: Optional[float]) -> Optional[float]:
    """
    Return on Capital Employed = (EBIT / Capital Employed) × 100

    Capital Employed = Total Assets - Current Liabilities

    Returns None if capital employed is zero or negative.
    """
    if ebit is None or total_assets is None or current_liabilities is None:
        return None
    capital_employed = total_assets - current_liabilities
    if capital_employed <= 0:
        return None
    return (ebit / capital_employed) * 100


def roa(pat: Optional[float], total_assets: Optional[float]) -> Optional[float]:
    """
    Return on Assets = (PAT / Total Assets) × 100
    """
    if pat is None or total_assets is None or total_assets <= 0:
        return None
    return (pat / total_assets) * 100


# ═══════════════════════════════════════════════════════════════════════
#  BALANCE SHEET RATIOS
# ═══════════════════════════════════════════════════════════════════════

def debt_to_equity(total_debt: Optional[float], equity: Optional[float]) -> Optional[float]:
    """
    Debt-to-Equity Ratio = Total Debt / Equity

    Returns None if equity is zero or negative.
    Returns 0 if total_debt is 0.
    """
    if total_debt is None or equity is None or equity <= 0:
        return None
    return total_debt / equity


def net_debt_to_ebitda(total_debt: Optional[float], cash: Optional[float],
                        ebitda: Optional[float]) -> Optional[float]:
    """
    Net Debt / EBITDA = (Total Debt - Cash) / EBITDA

    Returns None if EBITDA is zero or negative.
    A negative result means the company has net cash (good sign).
    """
    if total_debt is None or cash is None or ebitda is None or ebitda <= 0:
        return None
    net_debt = total_debt - (cash or 0)
    return net_debt / ebitda


def interest_coverage(ebit: Optional[float], finance_cost: Optional[float]) -> Optional[float]:
    """
    Interest Coverage Ratio = EBIT / Finance Cost

    Higher is better. Returns None if finance cost is zero (debt-free).
    """
    if ebit is None or finance_cost is None or finance_cost == 0:
        return None
    return ebit / finance_cost


def current_ratio(current_assets: Optional[float],
                   current_liabilities: Optional[float]) -> Optional[float]:
    """
    Current Ratio = Current Assets / Current Liabilities

    > 1.5 is generally healthy.
    """
    if current_assets is None or current_liabilities is None or current_liabilities == 0:
        return None
    return current_assets / current_liabilities


def quick_ratio(current_assets: Optional[float], inventory: Optional[float],
                current_liabilities: Optional[float]) -> Optional[float]:
    """
    Quick Ratio = (Current Assets - Inventory) / Current Liabilities

    More conservative than current ratio; excludes illiquid inventory.
    """
    if current_assets is None or current_liabilities is None or current_liabilities == 0:
        return None
    inv = inventory or 0
    return (current_assets - inv) / current_liabilities


# ═══════════════════════════════════════════════════════════════════════
#  CASH FLOW RATIOS
# ═══════════════════════════════════════════════════════════════════════

def cfo_to_pat(cfo: Optional[float], pat: Optional[float]) -> Optional[float]:
    """
    CFO / PAT ratio.

    A healthy company should have CFO/PAT ≈ 1 or greater.
    If PAT is positive but CFO is much lower, earnings quality is questionable.

    Returns None if PAT is zero or negative.
    """
    if cfo is None or pat is None or pat <= 0:
        return None
    return cfo / pat


def cfo_to_ebitda(cfo: Optional[float], ebitda: Optional[float]) -> Optional[float]:
    """
    CFO / EBITDA ratio. Measures cash conversion of operating profits.
    """
    if cfo is None or ebitda is None or ebitda <= 0:
        return None
    return cfo / ebitda


def free_cash_flow(cfo: Optional[float], capex: Optional[float]) -> Optional[float]:
    """
    Free Cash Flow = CFO - Capex

    Capex is typically stored as a positive number representing outflow.
    """
    if cfo is None or capex is None:
        return None
    return cfo - abs(capex)


def fcf_margin(fcf: Optional[float], revenue: Optional[float]) -> Optional[float]:
    """
    FCF Margin = (FCF / Revenue) × 100
    """
    if fcf is None or revenue is None or revenue == 0:
        return None
    return (fcf / revenue) * 100


def fcf_to_pat(fcf: Optional[float], pat: Optional[float]) -> Optional[float]:
    """
    FCF / PAT ratio. Measures how much of the profit converts to free cash.
    """
    if fcf is None or pat is None or pat <= 0:
        return None
    return fcf / pat


def capex_to_revenue(capex: Optional[float], revenue: Optional[float]) -> Optional[float]:
    """
    Capex / Revenue = |Capex| / Revenue × 100

    Measures capital intensity of the business.
    """
    if capex is None or revenue is None or revenue == 0:
        return None
    return (abs(capex) / revenue) * 100


# ═══════════════════════════════════════════════════════════════════════
#  WORKING CAPITAL CALCULATIONS
# ═══════════════════════════════════════════════════════════════════════

def receivable_days(receivables: Optional[float], revenue: Optional[float]) -> Optional[float]:
    """
    Receivable Days = (Receivables / Revenue) × 365

    How many days it takes to collect payments from customers.
    """
    if receivables is None or revenue is None or revenue == 0:
        return None
    return (receivables / revenue) * 365


def inventory_days(inventory: Optional[float], cost_of_revenue: Optional[float]) -> Optional[float]:
    """
    Inventory Days = (Inventory / Cost of Revenue) × 365

    How many days inventory sits before being sold.
    Falls back to revenue if COGS is unavailable.
    """
    if inventory is None or cost_of_revenue is None or cost_of_revenue == 0:
        return None
    return (inventory / cost_of_revenue) * 365


def payable_days(current_liabilities: Optional[float],
                  cost_of_revenue: Optional[float]) -> Optional[float]:
    """
    Payable Days = (Current Liabilities / Cost of Revenue) × 365

    How many days the company takes to pay its suppliers.
    This is a simplification; ideally use trade payables only.
    """
    if current_liabilities is None or cost_of_revenue is None or cost_of_revenue == 0:
        return None
    return (current_liabilities / cost_of_revenue) * 365


def cash_conversion_cycle(recv_days: Optional[float], inv_days: Optional[float],
                           pay_days: Optional[float]) -> Optional[float]:
    """
    Cash Conversion Cycle = Receivable Days + Inventory Days - Payable Days

    Lower is better. Negative means the company gets paid before paying suppliers.
    """
    if recv_days is None or inv_days is None or pay_days is None:
        return None
    return recv_days + inv_days - pay_days


# ═══════════════════════════════════════════════════════════════════════
#  VALUATION CALCULATIONS (used in Phase 3, defined here for completeness)
# ═══════════════════════════════════════════════════════════════════════

def pe_ratio(price: Optional[float], eps: Optional[float]) -> Optional[float]:
    """
    Price-to-Earnings = Price / EPS

    Returns None if EPS is zero or negative (P/E is meaningless for loss-making).
    """
    if price is None or eps is None or eps <= 0:
        return None
    return price / eps


def pb_ratio(price: Optional[float], book_value_per_share: Optional[float]) -> Optional[float]:
    """
    Price-to-Book = Price / Book Value per Share
    """
    if price is None or book_value_per_share is None or book_value_per_share <= 0:
        return None
    return price / book_value_per_share


def ev_to_ebitda(market_cap: Optional[float], total_debt: Optional[float],
                  cash: Optional[float], ebitda: Optional[float]) -> Optional[float]:
    """
    EV/EBITDA = Enterprise Value / EBITDA

    Enterprise Value = Market Cap + Total Debt - Cash

    Returns None if EBITDA is zero or negative.
    """
    if market_cap is None or ebitda is None or ebitda <= 0:
        return None
    debt = total_debt or 0
    c = cash or 0
    ev = market_cap + debt - c
    return ev / ebitda


def price_to_sales(market_cap: Optional[float], revenue: Optional[float]) -> Optional[float]:
    """
    Price-to-Sales = Market Cap / Revenue
    """
    if market_cap is None or revenue is None or revenue <= 0:
        return None
    return market_cap / revenue


# ═══════════════════════════════════════════════════════════════════════
#  AGGREGATE CALCULATION HELPER
# ═══════════════════════════════════════════════════════════════════════

def calculate_all_ratios(
    income: Dict[str, Any],
    balance: Dict[str, Any],
    cashflow: Dict[str, Any],
    prev_income: Optional[Dict[str, Any]] = None,
    price: Optional[float] = None,
    market_cap: Optional[float] = None,
) -> Dict[str, Optional[float]]:
    """
    Calculates all financial ratios for a single period given
    income statement, balance sheet, and cash flow data.

    Returns a dictionary of metric_name -> value (or None if unavailable).
    """
    result = {}

    # ── Profitability ──
    result["gross_margin"] = gross_margin(income.get("revenue"), income.get("cost_of_revenue"))
    result["ebitda_margin"] = ebitda_margin(income.get("ebitda"), income.get("revenue"))
    result["ebit_margin"] = ebit_margin(income.get("ebit"), income.get("revenue"))
    result["pat_margin"] = pat_margin(income.get("pat"), income.get("revenue"))
    result["roe"] = roe(income.get("pat"), balance.get("equity"))
    result["roce"] = roce(income.get("ebit"), balance.get("total_assets"), balance.get("current_liabilities"))
    result["roa"] = roa(income.get("pat"), balance.get("total_assets"))

    # ── Balance Sheet ──
    result["debt_to_equity"] = debt_to_equity(balance.get("total_debt"), balance.get("equity"))
    result["net_debt_to_ebitda"] = net_debt_to_ebitda(
        balance.get("total_debt"), balance.get("cash_and_equivalents"), income.get("ebitda")
    )
    result["interest_coverage"] = interest_coverage(income.get("ebit"), income.get("finance_cost"))
    result["current_ratio"] = current_ratio(balance.get("current_assets"), balance.get("current_liabilities"))
    result["quick_ratio"] = quick_ratio(
        balance.get("current_assets"), balance.get("inventory"), balance.get("current_liabilities")
    )

    # ── Cash Flow ──
    result["cfo_to_pat"] = cfo_to_pat(cashflow.get("cfo"), income.get("pat"))
    result["cfo_to_ebitda"] = cfo_to_ebitda(cashflow.get("cfo"), income.get("ebitda"))
    fcf_val = free_cash_flow(cashflow.get("cfo"), cashflow.get("capex"))
    result["fcf"] = fcf_val
    result["fcf_margin"] = fcf_margin(fcf_val, income.get("revenue"))
    result["fcf_to_pat"] = fcf_to_pat(fcf_val, income.get("pat"))
    result["capex_to_revenue"] = capex_to_revenue(cashflow.get("capex"), income.get("revenue"))

    # ── Working Capital ──
    result["receivable_days"] = receivable_days(balance.get("receivables"), income.get("revenue"))
    result["inventory_days"] = inventory_days(balance.get("inventory"), income.get("cost_of_revenue"))
    result["payable_days"] = payable_days(balance.get("current_liabilities"), income.get("cost_of_revenue"))
    result["cash_conversion_cycle"] = cash_conversion_cycle(
        result["receivable_days"], result["inventory_days"], result["payable_days"]
    )

    # ── YoY Growth (requires previous period) ──
    if prev_income:
        result["revenue_yoy"] = yoy_growth(income.get("revenue"), prev_income.get("revenue"))
        result["ebitda_yoy"] = yoy_growth(income.get("ebitda"), prev_income.get("ebitda"))
        result["pat_yoy"] = yoy_growth(income.get("pat"), prev_income.get("pat"))
        result["eps_growth"] = yoy_growth(income.get("eps"), prev_income.get("eps"))
    else:
        result["revenue_yoy"] = None
        result["ebitda_yoy"] = None
        result["pat_yoy"] = None
        result["eps_growth"] = None

    # ── Valuation (requires price/market cap) ──
    result["pe_ratio"] = pe_ratio(price, income.get("eps"))
    result["price_to_sales"] = price_to_sales(market_cap, income.get("revenue"))
    result["ev_to_ebitda"] = ev_to_ebitda(
        market_cap, balance.get("total_debt"),
        balance.get("cash_and_equivalents"), income.get("ebitda")
    )

    return result

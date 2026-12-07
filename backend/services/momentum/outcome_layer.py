# ──────────────────────────────────────────────────────────────────────
# Outcome Layer: Isolated Post-Listing Performance Tracking
# Strictly quarantined: NEVER used as input for historical predictions
# ──────────────────────────────────────────────────────────────────────

from dataclasses import dataclass, asdict
from typing import Dict, Any, List, Optional
import numpy as np


@dataclass
class OutcomeMetrics:
    """
    Isolated post-listing outcomes over 5, 10, 20, and 30 trading days.
    Contains both continuous performance metrics and binary threshold labels.
    """
    record_id: str
    company: str
    issue_price: float
    listing_price: Optional[float] = None
    listing_day_return_pct: Optional[float] = None

    # Key day closes (Trading Days 1, 2, 3, 5, 10, 20, 30)
    day_1_close: Optional[float] = None
    day_1_return_pct: Optional[float] = None
    day_2_close: Optional[float] = None
    day_3_close: Optional[float] = None
    day_5_close: Optional[float] = None
    day_10_close: Optional[float] = None
    day_20_close: Optional[float] = None
    day_30_close: Optional[float] = None

    # Cumulative post-listing return horizons from Issue Price
    return_5d_pct: Optional[float] = None
    return_10d_pct: Optional[float] = None
    return_20d_pct: Optional[float] = None
    return_30d_pct: Optional[float] = None

    # Cumulative returns from Listing Day Close (Day 1)
    return_post_listing_5d_pct: Optional[float] = None
    return_post_listing_10d_pct: Optional[float] = None
    return_post_listing_20d_pct: Optional[float] = None
    return_post_listing_30d_pct: Optional[float] = None

    # Extremes within 30 trading days
    maximum_price_within_30d: Optional[float] = None
    minimum_price_within_30d: Optional[float] = None
    maximum_gain_within_30d_pct: Optional[float] = None
    maximum_drawdown_within_30d_pct: Optional[float] = None
    days_to_maximum_gain: Optional[int] = None
    days_to_maximum_drawdown: Optional[int] = None
    volatility_30d_pct: Optional[float] = None

    # Primary 30-Day Classification Binary Targets
    target_30d_20_plus: Optional[int] = None
    target_30d_30_plus: Optional[int] = None
    target_30d_40_plus: Optional[int] = None
    target_30d_50_plus: Optional[int] = None

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


class IpoOutcomeLayer:
    """
    Computes and manages isolated post-listing outcome metrics.
    Guarantees strict separation from feature generation.
    """

    @staticmethod
    def compute_from_daily_prices(
        record_id: str,
        company: str,
        issue_price: float,
        listing_price: Optional[float],
        daily_closes: List[float],  # Ordered sequence Day 1 through Day N (up to 30)
    ) -> OutcomeMetrics:
        """
        Computes the complete outcome layer from daily closing prices.
        """
        if issue_price <= 0:
            raise ValueError(f"Issue price must be positive, got {issue_price}")

        if not daily_closes:
            return OutcomeMetrics(
                record_id=record_id,
                company=company,
                issue_price=issue_price,
                listing_price=listing_price,
            )

        n = len(daily_closes)
        d1 = daily_closes[0]
        listing_ret = round(((listing_price - issue_price) / issue_price) * 100.0, 2) if listing_price else None
        d1_ret = round(((d1 - issue_price) / issue_price) * 100.0, 2)

        d2 = daily_closes[1] if n >= 2 else None
        d3 = daily_closes[2] if n >= 3 else None
        d5 = daily_closes[4] if n >= 5 else None
        d10 = daily_closes[9] if n >= 10 else None
        d20 = daily_closes[19] if n >= 20 else None
        d30 = daily_closes[29] if n >= 30 else None

        # Cumulative returns vs issue price
        ret_5d = round(((d5 - issue_price) / issue_price) * 100.0, 2) if d5 is not None else None
        ret_10d = round(((d10 - issue_price) / issue_price) * 100.0, 2) if d10 is not None else None
        ret_20d = round(((d20 - issue_price) / issue_price) * 100.0, 2) if d20 is not None else None
        ret_30d = round(((d30 - issue_price) / issue_price) * 100.0, 2) if d30 is not None else None

        # Cumulative returns vs listing day close (Day 1)
        ret_post_5d = round(((d5 - d1) / d1) * 100.0, 2) if d5 is not None and d1 > 0 else None
        ret_post_10d = round(((d10 - d1) / d1) * 100.0, 2) if d10 is not None and d1 > 0 else None
        ret_post_20d = round(((d20 - d1) / d1) * 100.0, 2) if d20 is not None and d1 > 0 else None
        ret_post_30d = round(((d30 - d1) / d1) * 100.0, 2) if d30 is not None and d1 > 0 else None

        # Window prices up to day 30
        window = daily_closes[:30]
        max_p = max(window)
        min_p = min(window)
        max_day = window.index(max_p) + 1
        min_day = window.index(min_p) + 1

        max_gain_pct = round(((max_p - issue_price) / issue_price) * 100.0, 2)
        # Max drawdown from peak within the 30-day window
        peak = window[0]
        max_dd = 0.0
        dd_day = 1
        for idx, price in enumerate(window):
            if price > peak:
                peak = price
            dd = (price - peak) / peak if peak > 0 else 0.0
            if dd < max_dd:
                max_dd = dd
                dd_day = idx + 1
        max_drawdown_pct = round(max_dd * 100.0, 2)

        # 30-day annualized volatility from daily log returns
        if len(window) >= 3:
            daily_returns = np.diff(np.log(window))
            vol_30d = round(float(np.std(daily_returns) * np.sqrt(252) * 100.0), 2)
        else:
            vol_30d = None

        # Binary labels based on 30-day return from Issue Price
        # (If 30D close is unavailable, evaluate max return within window)
        eval_return = ret_30d if ret_30d is not None else max_gain_pct

        t_20 = 1 if eval_return >= 20.0 else 0
        t_30 = 1 if eval_return >= 30.0 else 0
        t_40 = 1 if eval_return >= 40.0 else 0
        t_50 = 1 if eval_return >= 50.0 else 0

        return OutcomeMetrics(
            record_id=record_id,
            company=company,
            issue_price=issue_price,
            listing_price=listing_price,
            listing_day_return_pct=listing_ret,
            day_1_close=d1,
            day_1_return_pct=d1_ret,
            day_2_close=d2,
            day_3_close=d3,
            day_5_close=d5,
            day_10_close=d10,
            day_20_close=d20,
            day_30_close=d30,
            return_5d_pct=ret_5d,
            return_10d_pct=ret_10d,
            return_20d_pct=ret_20d,
            return_30d_pct=ret_30d,
            return_post_listing_5d_pct=ret_post_5d,
            return_post_listing_10d_pct=ret_post_10d,
            return_post_listing_20d_pct=ret_post_20d,
            return_post_listing_30d_pct=ret_post_30d,
            maximum_price_within_30d=max_p,
            minimum_price_within_30d=min_p,
            maximum_gain_within_30d_pct=max_gain_pct,
            maximum_drawdown_within_30d_pct=max_drawdown_pct,
            days_to_maximum_gain=max_day,
            days_to_maximum_drawdown=dd_day,
            volatility_30d_pct=vol_30d,
            target_30d_20_plus=t_20,
            target_30d_30_plus=t_30,
            target_30d_40_plus=t_40,
            target_30d_50_plus=t_50,
        )

    @staticmethod
    def audit_leakage_guard(feature_keys: List[str]) -> bool:
        """
        Enforces that NO outcome metric keys can ever exist inside feature dictionaries.
        Raises AssertionError if leakage attempt is detected.
        """
        forbidden_substrings = [
            "listing_day_return", "day_1_close", "day_2_close", "day_3_close",
            "day_5_close", "day_10_close", "day_20_close", "day_30_close",
            "return_5d", "return_10d", "return_20d", "return_30d",
            "return_post_listing", "maximum_gain", "maximum_drawdown",
            "target_30d_20_plus", "target_30d_30_plus", "target_30d_40_plus", "target_30d_50_plus"
        ]
        leaks = [k for k in feature_keys if any(f in k.lower() for f in forbidden_substrings)]
        if leaks:
            raise AssertionError(f"CRITICAL INFORMATION LEAKAGE: Outcome layer keys detected in features: {leaks}")
        return True

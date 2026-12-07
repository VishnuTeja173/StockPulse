# ──────────────────────────────────────────────────────────────────────
# Market & Sector Regime Engine
# Evaluates macro liquidity, volatility (India VIX), and sector momentum
# Strictly uses data known immediately prior to IPO listing/decision date
# ──────────────────────────────────────────────────────────────────────

from dataclasses import dataclass, asdict
from typing import Dict, Any, Optional


@dataclass
class MarketRegimeData:
    """
    Market environment metrics and deterministic regime classification.
    """
    decision_date: str
    nifty_return_1d_pct: Optional[float] = None
    nifty_return_5d_pct: Optional[float] = None
    nifty_return_20d_pct: Optional[float] = None
    nifty_return_60d_pct: Optional[float] = None
    nifty_volatility_annualized_pct: Optional[float] = None
    india_vix: Optional[float] = None
    market_drawdown_pct: Optional[float] = None  # Drawdown from 52-week high
    market_regime: str = "NEUTRAL"               # STRONG, POSITIVE, NEUTRAL, WEAK, STRESSED
    regime_score: float = 50.0                   # 0-100 scale

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class SectorRegimeData:
    """
    Sector momentum metrics relative to broader market.
    """
    sector: str
    sector_return_5d_pct: Optional[float] = None
    sector_return_20d_pct: Optional[float] = None
    sector_return_60d_pct: Optional[float] = None
    sector_relative_strength_20d: Optional[float] = None  # Sector 20D minus Nifty 20D
    sector_market_outperformance: bool = False
    sector_regime: str = "INLINE"                         # LEADING, OUTPERFORMING, INLINE, LAGGING, WEAK
    sector_momentum_score: float = 50.0                  # 0-100 scale

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def compute_market_regime(
    decision_date: str,
    nifty_1d: Optional[float] = None,
    nifty_5d: Optional[float] = None,
    nifty_20d: Optional[float] = None,
    nifty_60d: Optional[float] = None,
    nifty_vol: Optional[float] = None,
    india_vix: Optional[float] = None,
    market_dd: Optional[float] = None,
) -> MarketRegimeData:
    """
    Deterministically calculates market regime without future lookahead.
    
    Regime rules:
    - STRESSED: India VIX > 22 or 20D drawdown > -6% or 20D return < -4%
    - WEAK: NIFTY 20D < -1.5% or VIX between 18-22
    - NEUTRAL: NIFTY 20D between -1.5% and +2.0%, VIX 13-18
    - POSITIVE: NIFTY 20D > +2.0% and VIX < 16
    - STRONG: NIFTY 20D > +4.0%, NIFTY 60D > +6.0%, VIX < 14
    """
    vix = india_vix if india_vix is not None else 14.5
    ret_20d = nifty_20d if nifty_20d is not None else 0.0
    ret_60d = nifty_60d if nifty_60d is not None else 0.0
    dd = market_dd if market_dd is not None else 0.0

    score = 50.0

    # Trend contribution (max +/- 30 pts)
    if ret_20d >= 4.0:
        score += 25.0
    elif ret_20d >= 1.5:
        score += 15.0
    elif ret_20d <= -4.0:
        score -= 25.0
    elif ret_20d <= -1.5:
        score -= 15.0

    if ret_60d >= 6.0:
        score += 10.0
    elif ret_60d <= -6.0:
        score -= 10.0

    # Volatility / VIX contribution (max +/- 20 pts)
    if vix < 13.0:
        score += 15.0
    elif vix < 15.5:
        score += 5.0
    elif vix > 22.0:
        score -= 25.0
    elif vix > 18.0:
        score -= 12.0

    # Drawdown penalty
    if dd <= -8.0:
        score -= 15.0
    elif dd <= -4.0:
        score -= 5.0

    score = round(max(0.0, min(100.0, score)), 1)

    # Classify regime
    if vix >= 22.0 or dd <= -8.0 or score < 25.0:
        regime = "STRESSED"
    elif score < 42.0:
        regime = "WEAK"
    elif score <= 62.0:
        regime = "NEUTRAL"
    elif score <= 78.0:
        regime = "POSITIVE"
    else:
        regime = "STRONG"

    return MarketRegimeData(
        decision_date=decision_date,
        nifty_return_1d_pct=nifty_1d,
        nifty_return_5d_pct=nifty_5d,
        nifty_return_20d_pct=nifty_20d,
        nifty_return_60d_pct=nifty_60d,
        nifty_volatility_annualized_pct=nifty_vol,
        india_vix=india_vix,
        market_drawdown_pct=market_dd,
        market_regime=regime,
        regime_score=score,
    )


def compute_sector_regime(
    sector: str,
    sector_5d: Optional[float],
    sector_20d: Optional[float],
    sector_60d: Optional[float],
    nifty_20d: Optional[float],
) -> SectorRegimeData:
    """
    Computes sector momentum and relative outperformance vs NIFTY.
    """
    s_20d = sector_20d if sector_20d is not None else 0.0
    n_20d = nifty_20d if nifty_20d is not None else 0.0
    rel_strength = round(s_20d - n_20d, 2)
    outperformance = rel_strength > 0.0

    score = 50.0
    if rel_strength >= 5.0:
        score += 25.0
    elif rel_strength >= 1.5:
        score += 15.0
    elif rel_strength <= -5.0:
        score -= 25.0
    elif rel_strength <= -1.5:
        score -= 15.0

    if sector_5d is not None:
        if sector_5d >= 2.0:
            score += 10.0
        elif sector_5d <= -2.0:
            score -= 10.0

    score = round(max(0.0, min(100.0, score)), 1)

    if score >= 75.0:
        regime = "LEADING"
    elif score >= 60.0:
        regime = "OUTPERFORMING"
    elif score >= 45.0:
        regime = "INLINE"
    elif score >= 30.0:
        regime = "LAGGING"
    else:
        regime = "WEAK"

    return SectorRegimeData(
        sector=sector,
        sector_return_5d_pct=sector_5d,
        sector_return_20d_pct=sector_20d,
        sector_return_60d_pct=sector_60d,
        sector_relative_strength_20d=rel_strength,
        sector_market_outperformance=outperformance,
        sector_regime=regime,
        sector_momentum_score=score,
    )

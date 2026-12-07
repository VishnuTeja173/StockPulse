# ──────────────────────────────────────────────────────────────────────
# Pre-Listing Feature Engine
# Extracts and computes IPO structure, subscription quality, valuation setup,
# and incorporates market/sector regimes prior to listing
# ──────────────────────────────────────────────────────────────────────

from dataclasses import dataclass, asdict
from typing import Dict, Any, Optional
import math


@dataclass
class PreListingFeatures:
    """
    Standardized, leak-proof pre-listing feature vector for an IPO.
    Contains structural, subscription, valuation, fundamental, and regime features.
    """
    record_id: str
    company: str
    decision_date: str
    sector: str
    industry: str

    # ── 1. IPO Structure ──
    issue_price: float
    issue_size_cr: float
    fresh_issue_cr: Optional[float] = None
    ofs_cr: Optional[float] = None
    fresh_issue_pct: Optional[float] = None
    ofs_pct: Optional[float] = None
    post_issue_mcap_cr: Optional[float] = None
    post_issue_promoter_holding_pct: Optional[float] = None
    free_float_pct: Optional[float] = None
    anchor_percentage: Optional[float] = None

    # ── 2. Subscription Dynamics ──
    total_subscription_x: Optional[float] = None
    qib_subscription_x: Optional[float] = None
    nii_subscription_x: Optional[float] = None
    retail_subscription_x: Optional[float] = None
    qib_to_retail_ratio: Optional[float] = None
    qib_to_nii_ratio: Optional[float] = None
    nii_to_retail_ratio: Optional[float] = None
    qib_strength_score: Optional[float] = None          # 0-100
    retail_strength_score: Optional[float] = None       # 0-100
    institutional_dominance_score: Optional[float] = None # 0-100

    # ── 3. Valuation Setup ──
    pe_at_ipo: Optional[float] = None
    peer_median_pe: Optional[float] = None
    pe_premium_discount_pct: Optional[float] = None
    ev_ebitda_at_ipo: Optional[float] = None
    peer_median_ev_ebitda: Optional[float] = None
    ev_ebitda_premium_discount_pct: Optional[float] = None
    pb_at_ipo: Optional[float] = None
    peer_median_pb: Optional[float] = None
    pb_premium_discount_pct: Optional[float] = None
    peg_ratio: Optional[float] = None
    roce_vs_valuation: Optional[float] = None

    # ── 4. Fundamentals (Engine A Interfacing) ──
    revenue_cagr_3y_pct: Optional[float] = None
    pat_cagr_3y_pct: Optional[float] = None
    roce_pct: Optional[float] = None
    roe_pct: Optional[float] = None
    ebitda_margin_pct: Optional[float] = None
    pat_margin_pct: Optional[float] = None
    debt_equity: Optional[float] = None
    cfo_pat_ratio: Optional[float] = None
    fundamental_quality_score: Optional[float] = None
    governance_score: Optional[float] = None
    risk_score: Optional[float] = None
    confidence_score: Optional[float] = None

    # ── 5. Market & Sector Regime ──
    market_regime: str = "NEUTRAL"
    market_regime_score: float = 50.0
    india_vix: Optional[float] = None
    sector_regime: str = "INLINE"
    sector_momentum_score: float = 50.0
    sector_relative_strength_20d: Optional[float] = None

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def compute_pre_listing_features(
    record_id: str,
    company: str,
    decision_date: str,
    sector: str,
    industry: str,
    issue_price: float,
    issue_size_cr: float,
    fresh_issue_cr: Optional[float] = None,
    ofs_cr: Optional[float] = None,
    post_issue_mcap_cr: Optional[float] = None,
    promoter_holding_pct: Optional[float] = None,
    anchor_pct: Optional[float] = None,
    sub_total_x: Optional[float] = None,
    sub_qib_x: Optional[float] = None,
    sub_nii_x: Optional[float] = None,
    sub_retail_x: Optional[float] = None,
    pe_ipo: Optional[float] = None,
    peer_pe: Optional[float] = None,
    ev_ebitda_ipo: Optional[float] = None,
    peer_ev_ebitda: Optional[float] = None,
    pb_ipo: Optional[float] = None,
    peer_pb: Optional[float] = None,
    rev_cagr: Optional[float] = None,
    pat_cagr: Optional[float] = None,
    roce: Optional[float] = None,
    roe: Optional[float] = None,
    ebitda_margin: Optional[float] = None,
    pat_margin: Optional[float] = None,
    debt_eq: Optional[float] = None,
    cfo_pat: Optional[float] = None,
    fund_score: Optional[float] = None,
    gov_score: Optional[float] = None,
    risk_sc: Optional[float] = None,
    conf_sc: Optional[float] = None,
    mkt_regime: str = "NEUTRAL",
    mkt_score: float = 50.0,
    vix: Optional[float] = None,
    sec_regime: str = "INLINE",
    sec_score: float = 50.0,
    sec_rel_strength: Optional[float] = None,
) -> PreListingFeatures:
    """
    Computes all deterministic pre-listing features and ratio spreads.
    Adheres strictly to the NULL != 0 rule.
    """
    # 1. Structure
    fresh_pct = round((fresh_issue_cr / issue_size_cr) * 100.0, 1) if fresh_issue_cr and issue_size_cr > 0 else None
    ofs_pct = round((ofs_cr / issue_size_cr) * 100.0, 1) if ofs_cr and issue_size_cr > 0 else None
    free_float = round(100.0 - promoter_holding_pct, 1) if promoter_holding_pct is not None else None

    # 2. Subscription Ratios & Institutional Dominance
    qib_to_ret = round(sub_qib_x / sub_retail_x, 2) if sub_qib_x and sub_retail_x and sub_retail_x > 0 else None
    qib_to_nii = round(sub_qib_x / sub_nii_x, 2) if sub_qib_x and sub_nii_x and sub_nii_x > 0 else None
    nii_to_ret = round(sub_nii_x / sub_retail_x, 2) if sub_nii_x and sub_retail_x and sub_retail_x > 0 else None

    # QIB strength score (0-100 scale: > 100x = 100, 50x = 85, 20x = 70, 5x = 50, < 1.5x = 20)
    qib_score = None
    if sub_qib_x is not None:
        if sub_qib_x >= 100.0:
            qib_score = 100.0
        elif sub_qib_x >= 50.0:
            qib_score = 85.0 + ((sub_qib_x - 50.0) / 50.0) * 15.0
        elif sub_qib_x >= 20.0:
            qib_score = 70.0 + ((sub_qib_x - 20.0) / 30.0) * 15.0
        elif sub_qib_x >= 5.0:
            qib_score = 50.0 + ((sub_qib_x - 5.0) / 15.0) * 20.0
        elif sub_qib_x >= 1.0:
            qib_score = 30.0 + ((sub_qib_x - 1.0) / 4.0) * 20.0
        else:
            qib_score = max(5.0, sub_qib_x * 30.0)
        qib_score = round(qib_score, 1)

    # Retail strength score
    retail_score = None
    if sub_retail_x is not None:
        if sub_retail_x >= 30.0:
            retail_score = 100.0
        elif sub_retail_x >= 10.0:
            retail_score = 75.0 + ((sub_retail_x - 10.0) / 20.0) * 25.0
        elif sub_retail_x >= 3.0:
            retail_score = 50.0 + ((sub_retail_x - 3.0) / 7.0) * 25.0
        else:
            retail_score = max(10.0, sub_retail_x * 16.0)
        retail_score = round(retail_score, 1)

    # Institutional Dominance Score
    # Reflects high smart-money bidding (QIB + NII) relative to broad retail
    inst_dominance = None
    if qib_score is not None:
        if qib_to_ret is not None:
            if qib_to_ret >= 5.0:
                inst_dominance = min(100.0, qib_score * 1.1)
            elif qib_to_ret >= 2.0:
                inst_dominance = qib_score
            elif qib_to_ret >= 0.8:
                inst_dominance = qib_score * 0.9
            else:
                inst_dominance = qib_score * 0.75
        else:
            inst_dominance = qib_score
        inst_dominance = round(inst_dominance, 1)

    # 3. Valuation Spreads
    pe_prem_disc = round(((pe_ipo - peer_pe) / peer_pe) * 100.0, 1) if pe_ipo and peer_pe and peer_pe > 0 else None
    ev_prem_disc = round(((ev_ebitda_ipo - peer_ev_ebitda) / peer_ev_ebitda) * 100.0, 1) if ev_ebitda_ipo and peer_ev_ebitda and peer_ev_ebitda > 0 else None
    pb_prem_disc = round(((pb_ipo - peer_pb) / peer_pb) * 100.0, 1) if pb_ipo and peer_pb and peer_pb > 0 else None

    # PEG Ratio
    peg = None
    if pe_ipo and pat_cagr and pat_cagr > 0 and pe_ipo > 0:
        peg = round(pe_ipo / pat_cagr, 2)

    # ROCE vs Valuation
    roce_vs_val = None
    if roce and pe_ipo and pe_ipo > 0:
        roce_vs_val = round(roce / pe_ipo, 2)

    return PreListingFeatures(
        record_id=record_id,
        company=company,
        decision_date=decision_date,
        sector=sector,
        industry=industry,
        issue_price=issue_price,
        issue_size_cr=issue_size_cr,
        fresh_issue_cr=fresh_issue_cr,
        ofs_cr=ofs_cr,
        fresh_issue_pct=fresh_pct,
        ofs_pct=ofs_pct,
        post_issue_mcap_cr=post_issue_mcap_cr,
        post_issue_promoter_holding_pct=promoter_holding_pct,
        free_float_pct=free_float,
        anchor_percentage=anchor_pct,
        total_subscription_x=sub_total_x,
        qib_subscription_x=sub_qib_x,
        nii_subscription_x=sub_nii_x,
        retail_subscription_x=sub_retail_x,
        qib_to_retail_ratio=qib_to_ret,
        qib_to_nii_ratio=qib_to_nii,
        nii_to_retail_ratio=nii_to_ret,
        qib_strength_score=qib_score,
        retail_strength_score=retail_score,
        institutional_dominance_score=inst_dominance,
        pe_at_ipo=pe_ipo,
        peer_median_pe=peer_pe,
        pe_premium_discount_pct=pe_prem_disc,
        ev_ebitda_at_ipo=ev_ebitda_ipo,
        peer_median_ev_ebitda=peer_ev_ebitda,
        ev_ebitda_premium_discount_pct=ev_prem_disc,
        pb_at_ipo=pb_ipo,
        peer_median_pb=peer_pb,
        pb_premium_discount_pct=pb_prem_disc,
        peg_ratio=peg,
        roce_vs_valuation=roce_vs_val,
        revenue_cagr_3y_pct=rev_cagr,
        pat_cagr_3y_pct=pat_cagr,
        roce_pct=roce,
        roe_pct=roe,
        ebitda_margin_pct=ebitda_margin,
        pat_margin_pct=pat_margin,
        debt_equity=debt_eq,
        cfo_pat_ratio=cfo_pat,
        fundamental_quality_score=fund_score,
        governance_score=gov_score,
        risk_score=risk_sc,
        confidence_score=conf_sc,
        market_regime=mkt_regime,
        market_regime_score=mkt_score,
        india_vix=vix,
        sector_regime=sec_regime,
        sector_momentum_score=sec_score,
        sector_relative_strength_20d=sec_rel_strength,
    )

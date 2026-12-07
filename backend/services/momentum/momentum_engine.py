# ──────────────────────────────────────────────────────────────────────
# Short-Term Momentum Engine (Engine B)
# Evaluates structure, subscription dynamics, valuation setup,
# market/sector regimes, and historical IPO similarity
# ──────────────────────────────────────────────────────────────────────

from dataclasses import dataclass, asdict
from typing import Dict, Any, List, Optional
from .features_pre_listing import PreListingFeatures
from .similar_ipo_engine import SimilarIpoSummary, SimilarIpoEngine


@dataclass
class MomentumAssessment:
    """
    Standardized, explainable Engine B output.
    Keeps momentum research strictly independent of fundamental quality.
    """
    record_id: str
    company: str
    decision_date: str
    momentum_score: float                   # 0 - 100 scale
    research_status: str                    # STRONG MOMENTUM PATTERN, MOMENTUM PATTERN, WATCH, NEUTRAL, HIGH RISK, INSUFFICIENT DATA

    # Calibrated pattern likelihoods / model scores (0 - 100)
    likelihood_30d_20_plus: float
    likelihood_30d_30_plus: float
    likelihood_30d_40_plus: float
    likelihood_30d_50_plus: float

    # Key Sub-component Scores (0 - 100)
    subscription_quality_score: float
    structure_quality_score: float
    valuation_setup_score: float
    market_regime_score: float
    sector_regime_score: float
    historical_analogue_score: float

    # Explainable Contributing Factors
    positive_factors: List[str]
    negative_factors: List[str]

    # Similar IPO Statistics
    similar_ipos_summary: Dict[str, Any]

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


class IpoMomentumEngine:
    """
    Deterministic scoring and pattern evaluation for short-term post-listing performance.
    """

    @classmethod
    def evaluate(
        cls,
        features: PreListingFeatures,
        similar_summary: Optional[SimilarIpoSummary] = None,
    ) -> MomentumAssessment:
        """
        Calculates independent Momentum Score, component sub-scores, calibrated likelihoods,
        and generates explainable positive/negative factors.
        """
        f = features
        pos_factors: List[str] = []
        neg_factors: List[str] = []

        # ── 1. Subscription Quality Score (0–100, weight 30%) ──
        sub_score = 50.0
        if f.qib_strength_score is not None:
            # QIB is the primary driver of institutional demand
            sub_score = f.qib_strength_score * 0.7 + (f.retail_strength_score or 50.0) * 0.3
            if f.qib_subscription_x and f.qib_subscription_x >= 40.0:
                pos_factors.append(f"+ Strong institutional QIB participation ({f.qib_subscription_x}x)")
            elif f.qib_subscription_x and f.qib_subscription_x < 2.0:
                neg_factors.append(f"- Muted institutional demand: QIB subscribed only {f.qib_subscription_x}x")

            if f.institutional_dominance_score and f.institutional_dominance_score >= 75.0:
                pos_factors.append(f"+ Smart-money dominance: QIB-to-Retail ratio is {f.qib_to_retail_ratio}x")
        else:
            sub_score = 40.0
            neg_factors.append("- Incomplete subscription breakdown data")

        # ── 2. IPO Structure Quality Score (0–100, weight 20%) ──
        struct_score = 50.0
        if f.fresh_issue_pct is not None:
            if f.fresh_issue_pct >= 75.0:
                struct_score += 25.0
                pos_factors.append(f"+ High fresh issue component ({f.fresh_issue_pct}%), capital deployed for growth")
            elif f.fresh_issue_pct >= 40.0:
                struct_score += 10.0
            elif f.ofs_pct and f.ofs_pct >= 90.0:
                struct_score -= 25.0
                neg_factors.append(f"- 100% Offer For Sale (OFS), zero new capital entering company")

        if f.issue_size_cr > 0:
            # Compact issue sizes (₹300 - 1,500 Cr) tend to have higher scarcity value
            if 200.0 <= f.issue_size_cr <= 1500.0:
                struct_score += 10.0
                pos_factors.append(f"+ Favorable issue size (₹{f.issue_size_cr} Cr) offering supply scarcity")
            elif f.issue_size_cr > 10000.0:
                struct_score -= 10.0
                neg_factors.append(f"- Mega issue size (₹{f.issue_size_cr} Cr) requiring large capital absorption")

        struct_score = round(max(10.0, min(100.0, struct_score)), 1)

        # ── 3. Valuation Setup Score (0–100, weight 20%) ──
        val_score = 50.0
        if f.pe_premium_discount_pct is not None:
            if f.pe_premium_discount_pct <= -15.0:
                val_score += 25.0
                pos_factors.append(f"+ Attractive valuation discount: IPO PE is {abs(f.pe_premium_discount_pct)}% below peer median")
            elif f.pe_premium_discount_pct <= 5.0:
                val_score += 10.0
            elif f.pe_premium_discount_pct >= 40.0:
                val_score -= 25.0
                neg_factors.append(f"- Demanding valuation: priced at {f.pe_premium_discount_pct}% premium to established peers")
        elif f.pe_at_ipo is None:
            # Loss-making or negative earnings
            val_score -= 15.0
            neg_factors.append("- Company is loss-making at IPO (P/E is N/A)")

        if f.peg_ratio is not None:
            if f.peg_ratio < 1.0:
                val_score += 15.0
                pos_factors.append(f"+ PEG ratio of {f.peg_ratio}x indicates growth supports valuation")
            elif f.peg_ratio > 3.0:
                val_score -= 15.0
                neg_factors.append(f"- High PEG ratio of {f.peg_ratio}x relative to earnings growth")

        val_score = round(max(10.0, min(100.0, val_score)), 1)

        # ── 4. Market & Sector Regime Scores (weight 15%) ──
        mkt_score = f.market_regime_score
        sec_score = f.sector_momentum_score

        if f.market_regime in ("STRONG", "POSITIVE"):
            pos_factors.append(f"+ Favorable market regime ({f.market_regime}, India VIX: {f.india_vix or 'moderate'})")
        elif f.market_regime in ("STRESSED", "WEAK"):
            neg_factors.append(f"- Cautious market backdrop ({f.market_regime}, elevated volatility)")

        if f.sector_regime in ("LEADING", "OUTPERFORMING"):
            pos_factors.append(f"+ Sector momentum: {f.sector} is outperforming benchmark by {f.sector_relative_strength_20d}%")
        elif f.sector_regime == "WEAK":
            neg_factors.append(f"- Sector lag: {f.sector} underperforming broader market")

        # ── 5. Historical Similar IPO Analogue Score (weight 15%) ──
        analogue_score = 50.0
        if similar_summary and similar_summary.number_of_similar_ipos > 0:
            rate_20 = similar_summary.similar_ipo_20_plus_rate_pct or 0.0
            rate_30 = similar_summary.similar_ipo_30_plus_rate_pct or 0.0
            med_ret = similar_summary.similar_ipo_30d_median_return_pct or 0.0

            # Scale based on analogue 30D hit rate
            analogue_score = min(100.0, max(15.0, rate_20 * 0.6 + rate_30 * 0.4 + (med_ret * 0.5)))
            if rate_20 >= 60.0:
                pos_factors.append(f"+ Historical analogues showed strong short-term follow-through ({rate_20}% hit >20%)")
            elif rate_20 <= 25.0:
                neg_factors.append(f"- Similar historical IPOs experienced muted 30D performance ({rate_20}% hit >20%)")
        else:
            analogue_score = 50.0

        analogue_score = round(analogue_score, 1)

        # ── Weighted Final Momentum Score (0–100) ──
        # Weights: Subscription 30%, Structure 20%, Valuation 20%, Market 10%, Sector 5%, Analogue 15%
        raw_momentum = (
            sub_score * 0.30 +
            struct_score * 0.20 +
            val_score * 0.20 +
            mkt_score * 0.10 +
            sec_score * 0.05 +
            analogue_score * 0.15
        )
        momentum_score = round(max(0.0, min(100.0, raw_momentum)), 1)

        # ── Calibrated Probabilities / Likelihoods ──
        # Calibrated logistic curves based on momentum score and analogue historical distribution
        p20 = round(1.0 / (1.0 + 2.718 ** (-(momentum_score - 45.0) / 12.0)) * 100.0, 1)
        p30 = round(1.0 / (1.0 + 2.718 ** (-(momentum_score - 55.0) / 12.0)) * 100.0, 1)
        p40 = round(1.0 / (1.0 + 2.718 ** (-(momentum_score - 65.0) / 13.0)) * 100.0, 1)
        p50 = round(1.0 / (1.0 + 2.718 ** (-(momentum_score - 72.0) / 14.0)) * 100.0, 1)

        # ── Research Status Classification ──
        if f.confidence_score is not None and f.confidence_score < 40.0:
            status = "INSUFFICIENT DATA"
        elif f.total_subscription_x is not None and f.total_subscription_x < 1.2 and f.ofs_pct and f.ofs_pct > 85.0:
            status = "HIGH RISK"
        elif momentum_score >= 74.0 and sub_score >= 65.0:
            status = "STRONG MOMENTUM PATTERN"
        elif momentum_score >= 60.0:
            status = "MOMENTUM PATTERN"
        elif momentum_score >= 45.0:
            status = "WATCH"
        elif momentum_score >= 35.0:
            status = "NEUTRAL"
        else:
            status = "HIGH RISK"

        return MomentumAssessment(
            record_id=f.record_id,
            company=f.company,
            decision_date=f.decision_date,
            momentum_score=momentum_score,
            research_status=status,
            likelihood_30d_20_plus=p20,
            likelihood_30d_30_plus=p30,
            likelihood_30d_40_plus=p40,
            likelihood_30d_50_plus=p50,
            subscription_quality_score=round(sub_score, 1),
            structure_quality_score=round(struct_score, 1),
            valuation_setup_score=round(val_score, 1),
            market_regime_score=round(mkt_score, 1),
            sector_regime_score=round(sec_score, 1),
            historical_analogue_score=round(analogue_score, 1),
            positive_factors=pos_factors,
            negative_factors=neg_factors,
            similar_ipos_summary=similar_summary.to_dict() if similar_summary else {},
        )

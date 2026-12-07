# ──────────────────────────────────────────────────────────────────────
# Live Engine B Evaluator
# Evaluates ONLY:
#   1. IPOs going to list (OPEN, UPCOMING, LISTING_TODAY)
#   2. The last N recently listed IPOs (default: last 3 listed)
# Uses strict point-in-time historical analogues for similarity matching.
# ──────────────────────────────────────────────────────────────────────

import logging
from datetime import date
from typing import Any, Dict, List, Optional

import yfinance as yf
from sqlalchemy.orm import Session, joinedload

from models_ipo import IpoCompany, IncomeStatement, Shareholding
from services.financial_engine import cagr
from services.ipo_buy_engine import compute_buy_analysis
from services.live_ipo_collector import classify_ipo_phase
from services.momentum.benchmark_data import BENCHMARK_10_IPOS
from services.momentum.features_pre_listing import compute_pre_listing_features
from services.momentum.market_regime import compute_market_regime
from services.momentum.momentum_engine import IpoMomentumEngine
from services.momentum.outcome_layer import IpoOutcomeLayer
from services.momentum.similar_ipo_engine import SimilarIpoEngine

logger = logging.getLogger(__name__)


def get_current_market_regime() -> Dict[str, Any]:
    """
    Fetch current NIFTY 50 & India VIX regime via yfinance.
    Falls back cleanly to NEUTRAL if offline or unavailable.
    """
    today_str = date.today().isoformat()
    try:
        nifty_hist = yf.Ticker("^NSEI").history(period="3mo", interval="1d")
        vix_hist = yf.Ticker("^INDIAVIX").history(period="5d", interval="1d")

        if not nifty_hist.empty and len(nifty_hist) >= 22:
            closes = nifty_hist["Close"]
            curr = float(closes.iloc[-1])
            ret_1d = ((curr / float(closes.iloc[-2])) - 1.0) * 100.0 if len(closes) >= 2 else 0.0
            ret_5d = ((curr / float(closes.iloc[-6])) - 1.0) * 100.0 if len(closes) >= 6 else 0.0
            ret_20d = ((curr / float(closes.iloc[-21])) - 1.0) * 100.0 if len(closes) >= 21 else 0.0
            ret_60d = ((curr / float(closes.iloc[0])) - 1.0) * 100.0
            high_3m = float(closes.max())
            dd_pct = ((curr - high_3m) / high_3m) * 100.0 if high_3m > 0 else 0.0
            vix_val = float(vix_hist["Close"].iloc[-1]) if not vix_hist.empty else 14.5

            regime = compute_market_regime(
                decision_date=today_str,
                nifty_1d=round(ret_1d, 2),
                nifty_5d=round(ret_5d, 2),
                nifty_20d=round(ret_20d, 2),
                nifty_60d=round(ret_60d, 2),
                india_vix=round(vix_val, 2),
                market_dd=round(dd_pct, 2),
            )
            return regime.to_dict()
    except Exception as exc:
        logger.debug(f"Live NIFTY/VIX regime fallback to NEUTRAL: {exc}")

    return compute_market_regime(decision_date=today_str).to_dict()


def _build_historical_analogue_pool() -> List[Dict[str, Any]]:
    """Build point-in-time historical IPO universe from verified benchmark records."""
    pool: List[Dict[str, Any]] = []
    for raw in BENCHMARK_10_IPOS:
        outcomes = IpoOutcomeLayer.compute_from_daily_prices(
            record_id=raw["record_id"],
            company=raw["company"],
            issue_price=raw["issue_price"],
            listing_price=raw.get("listing_price"),
            daily_closes=raw["daily_closes"],
        )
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
        pool.append({"features": f.to_dict(), "outcomes": outcomes.to_dict()})
    return pool


def evaluate_active_and_recent_momentum(
    db: Session,
    last_listed_limit: int = 3,
    segment: Optional[str] = None,
    use_live_regime: bool = True,
) -> Dict[str, Any]:
    """
    Evaluate Engine B (Short-Term Momentum) + Buy % for strictly:
      - All IPOs going to list (OPEN, UPCOMING, LISTING_TODAY)
      - Only the last `last_listed_limit` (default 3) LISTED IPOs
    """
    query = db.query(IpoCompany).options(
        joinedload(IpoCompany.ipo_detail),
        joinedload(IpoCompany.scores),
        joinedload(IpoCompany.market_analysis),
        joinedload(IpoCompany.sentiment_snapshots),
    )
    if segment and segment.strip().lower() != "all":
        query = query.filter(IpoCompany.segment.ilike(segment.strip()))

    all_companies = query.order_by(IpoCompany.listing_date.desc(), IpoCompany.id.desc()).all()

    today = date.today()
    going_to_list: List[tuple] = []
    listed: List[tuple] = []

    for c in all_companies:
        d = c.ipo_detail
        phase = classify_ipo_phase(
            d.ipo_open_date if d else None,
            d.ipo_close_date if d else None,
            d.listing_date if d else c.listing_date,
            today=today,
        )
        if phase in ("OPEN", "UPCOMING", "LISTING_TODAY"):
            going_to_list.append((c, phase))
        else:
            listed.append((c, phase))

    # Strictly keep all going-to-list + only the last N listed IPOs
    selected = going_to_list + listed[: max(0, last_listed_limit)]

    mkt_regime = get_current_market_regime() if use_live_regime else compute_market_regime(today.isoformat()).to_dict()
    analogue_pool = _build_historical_analogue_pool()

    evaluations: List[Dict[str, Any]] = []
    running_open_count = 0
    high_momentum_count = 0
    momentum_scores: List[float] = []
    buy_pcts: List[float] = []

    for c, phase in selected:
        d = c.ipo_detail
        sc = c.scores[0] if c.scores else None
        ma = c.market_analysis
        sent = c.sentiment_snapshots[0] if c.sentiment_snapshots else None

        if phase == "OPEN":
            running_open_count += 1

        incomes = (
            db.query(IncomeStatement)
            .filter(IncomeStatement.company_id == c.id, IncomeStatement.period_type == "annual")
            .order_by(IncomeStatement.period_end_date.asc())
            .all()
        )
        revs = [inc.revenue for inc in incomes if inc.revenue is not None]
        pats = [inc.pat for inc in incomes if inc.pat is not None]
        rev_cagr_3y = cagr(revs[0], revs[-1], len(revs) - 1) if len(revs) >= 2 else None
        pat_cagr_3y = cagr(pats[0], pats[-1], len(pats) - 1) if len(pats) >= 2 else None

        latest_inc = incomes[-1] if incomes else None
        issue_px = (d.issue_price if d else None) or c.current_price or 0.0
        pe_ipo = round(issue_px / latest_inc.eps, 2) if (issue_px > 0 and latest_inc and latest_inc.eps and latest_inc.eps > 0) else None

        sh = (
            db.query(Shareholding)
            .filter(Shareholding.company_id == c.id)
            .order_by(Shareholding.as_of_date.desc())
            .first()
        )
        promoter_pct = (d.promoter_holding_post_ipo or d.promoter_holding_pre_ipo) if d else (sh.promoter_holding if sh else None)

        decision_dt = str((d.ipo_close_date if d else None) or (d.listing_date if d else None) or c.listing_date or today)
        features = compute_pre_listing_features(
            record_id=f"DB_{c.id}",
            company=c.company_name,
            decision_date=decision_dt,
            sector=c.sector or "Diversified",
            industry=c.industry or "General",
            issue_price=float(issue_px),
            issue_size_cr=float((d.issue_size_cr if d else None) or 0.0),
            fresh_issue_cr=d.fresh_issue_cr if d else None,
            ofs_cr=d.ofs_cr if d else None,
            promoter_holding_pct=promoter_pct,
            sub_total_x=d.subscription_total if d else None,
            sub_qib_x=d.subscription_qib if d else None,
            sub_nii_x=d.subscription_nii if d else None,
            sub_retail_x=d.subscription_retail if d else None,
            pe_ipo=pe_ipo,
            rev_cagr=round(rev_cagr_3y, 1) if rev_cagr_3y is not None else None,
            pat_cagr=round(pat_cagr_3y, 1) if pat_cagr_3y is not None else None,
            fund_score=sc.fundamental_quality_score if sc else None,
            gov_score=sc.governance_score if sc else None,
            risk_sc=sc.risk_score if sc else None,
            conf_sc=sc.confidence_score if sc else None,
            mkt_regime=mkt_regime.get("market_regime", "NEUTRAL"),
            mkt_score=mkt_regime.get("regime_score", 50.0),
            vix=mkt_regime.get("india_vix"),
        )

        similar_summary = SimilarIpoEngine.compute_similarity(features.to_dict(), analogue_pool, top_k=3)
        assessment = IpoMomentumEngine.evaluate(features, similar_summary)

        if assessment.momentum_score >= 65.0:
            high_momentum_count += 1
        momentum_scores.append(assessment.momentum_score)

        # Attach Buy % analysis (persisted or baseline)
        if ma:
            buy_dict = {
                "primary_buy_pct": ma.primary_buy_pct,
                "secondary_buy_pct": ma.secondary_buy_pct,
                "buy_percentage": ma.buy_percentage,
                "action_label": ma.action_label,
                "secondary_action": ma.secondary_action,
                "live_price": ma.live_price,
                "return_vs_issue_pct": ma.return_vs_issue_pct,
                "sentiment_component": ma.sentiment_component,
            }
        else:
            scores_dict = {
                "final_research_score": sc.final_research_score or sc.overall_score,
                "fundamental_quality_score": sc.fundamental_quality_score,
                "business_quality_score": sc.business_quality_score,
                "governance_score": sc.governance_score,
                "valuation_score": sc.valuation_score,
                "ipo_quality_score": sc.ipo_quality_score,
                "risk_score": sc.risk_score,
                "confidence_score": sc.confidence_score,
                "is_critical_override": sc.is_critical_override,
            } if sc else {}
            sent_dict = {"overall_sentiment_score": sent.overall_sentiment_score} if sent else None
            buy_dict = compute_buy_analysis(
                company_name=c.company_name,
                ticker=c.ticker,
                segment=c.segment or "Mainboard",
                ipo_phase=phase,
                issue_price=d.issue_price if d else None,
                listing_price=d.listing_price if d else None,
                db_current_price=c.current_price,
                market_cap=c.market_cap,
                gmp_inr=d.gmp if d else None,
                sub_total=d.subscription_total if d else None,
                sub_qib=d.subscription_qib if d else None,
                fresh_issue_cr=d.fresh_issue_cr if d else None,
                ofs_cr=d.ofs_cr if d else None,
                scores=scores_dict,
                sentiment=sent_dict,
            )

        if buy_dict.get("buy_percentage") is not None:
            buy_pcts.append(float(buy_dict["buy_percentage"]))

        live_px = buy_dict.get("live_price") or c.current_price
        ret_vs_issue = buy_dict.get("return_vs_issue_pct")
        if ret_vs_issue is None and d:
            ret_vs_issue = d.listing_gain_loss_pct

        evaluations.append({
            "company_id": c.id,
            "ticker": c.ticker,
            "segment": c.segment or "Mainboard",
            "exchange": c.exchange,
            "ipo_phase": phase,
            "is_running": phase == "OPEN",
            "is_upcoming": phase in ("OPEN", "UPCOMING", "LISTING_TODAY"),
            "listing_date": str(c.listing_date) if c.listing_date else None,
            "issue_open_date": str(d.ipo_open_date) if (d and d.ipo_open_date) else None,
            "issue_close_date": str(d.ipo_close_date) if (d and d.ipo_close_date) else None,
            "gmp": d.gmp if d else None,
            "live_price": live_px,
            "features": features.to_dict(),
            "momentum": assessment.to_dict(),
            "buy_analysis": buy_dict,
            "outcomes": {
                "listing_day_return_pct": d.listing_gain_loss_pct if d else None,
                "return_vs_issue_pct": ret_vs_issue,
                "return_30d_pct": ret_vs_issue,
            },
        })

    return {
        "total_evaluated": len(evaluations),
        "cohort_rule": f"Going to List ({len(going_to_list)}) + Last {min(last_listed_limit, len(listed))} Listed",
        "counts": {
            "total": len(evaluations),
            "going_to_list": len(going_to_list),
            "running_open": running_open_count,
            "last_listed": min(last_listed_limit, len(listed)),
        },
        "cohort_summary": {
            "high_momentum_count": high_momentum_count,
            "avg_momentum_score": round(sum(momentum_scores) / len(momentum_scores), 1) if momentum_scores else 0.0,
            "avg_buy_pct": round(sum(buy_pcts) / len(buy_pcts), 1) if buy_pcts else 0.0,
        },
        "market_regime": mkt_regime,
        "evaluations": evaluations,
    }

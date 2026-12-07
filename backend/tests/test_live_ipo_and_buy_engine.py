# ──────────────────────────────────────────────────────────────────────
# Tests for Live Running IPO Collector, News & Social Sentiment Service,
# and Unified Primary & Secondary Market Buy-Percentage Engine
# ──────────────────────────────────────────────────────────────────────

import os
import sys
from datetime import date, timedelta
from unittest.mock import patch

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from database import Base
import models_ipo  # noqa: F401 - register IPO ORM tables
from models_ipo import IpoCompany, IpoDetail, IncomeStatement, BalanceSheet, CashFlowStatement, Shareholding
from services.live_ipo_collector import (
    classify_ipo_phase,
    merge_ipo_feed_records,
    parse_indian_date,
    parse_number,
    parse_price_band,
    sync_live_running_ipos,
)
from services.ipo_sentiment_service import (
    compute_ipo_sentiment,
    score_text_sentiment,
    analyze_and_store_ipo_sentiment,
)
from services.ipo_buy_engine import (
    compute_buy_analysis,
    analyze_company_buy_opportunity,
)


@pytest.fixture
def mem_db():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    TestingSession = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    db = TestingSession()
    try:
        yield db
    finally:
        db.close()


class TestLiveIpoCollector:
    def test_parsers(self):
        assert parse_indian_date("06-Dec-2026") == date(2026, 12, 6)
        assert parse_indian_date("2026-12-08") == date(2026, 12, 8)
        assert parse_indian_date("TBA") is None

        assert parse_price_band("₹100 - ₹108") == (100.0, 108.0)
        assert parse_price_band("463") == (463.0, 463.0)
        assert parse_number("₹1,250.50 Cr") == 1250.5
        assert parse_number("45.2x") == 45.2

    def test_classify_ipo_phase(self):
        today = date(2026, 12, 6)
        assert classify_ipo_phase(date(2026, 12, 5), date(2026, 12, 8), date(2026, 12, 12), today=today) == "OPEN"
        assert classify_ipo_phase(date(2026, 12, 10), date(2026, 12, 13), date(2026, 12, 17), today=today) == "UPCOMING"
        assert classify_ipo_phase(date(2026, 12, 1), date(2026, 12, 3), date(2026, 12, 6), today=today) == "LISTING_TODAY"
        assert classify_ipo_phase(date(2026, 11, 1), date(2026, 11, 4), date(2026, 11, 8), today=today) == "LISTED"

    def test_merge_and_sync_live_running_ipos(self, mem_db):
        today = date.today()
        nse_mock = [{
            "company_name": "SolarGrid India Ltd",
            "ticker": "SOLARGRID",
            "segment": "Mainboard",
            "exchange": "NSE",
            "sector": "Renewable Energy",
            "industry": "Solar EPC",
            "ipo_open_date": today - timedelta(days=1),
            "ipo_close_date": today + timedelta(days=1),
            "listing_date": today + timedelta(days=5),
            "price_band_low": 200.0,
            "price_band_high": 210.0,
            "issue_price": 210.0,
            "issue_size_cr": 1200.0,
            "lot_size": 70,
            "subscription_total": 12.4,
            "source": "NSE India",
        }]
        ig_mock = [{
            "company_name": "SolarGrid India",
            "segment": "Mainboard",
            "gmp": 55.0,
            "listing_gain_loss_pct": 26.19,
            "subscription_total": 14.8,
            "source": "InvestorGain",
        }]

        merged = merge_ipo_feed_records([nse_mock, ig_mock])
        assert len(merged) == 1
        assert merged[0]["ticker"] == "SOLARGRID"
        assert merged[0]["gmp"] == 55.0
        assert merged[0]["subscription_total"] == 14.8

        with patch("services.live_ipo_collector.fetch_nse_current_and_upcoming_ipos", return_value=nse_mock), \
             patch("services.live_ipo_collector.fetch_investorgain_live_gmp", return_value=ig_mock):
            res = sync_live_running_ipos(mem_db)

        assert res["status"] == "success"
        assert res["running_open"] == 1
        assert res["added"] == 1

        comp = mem_db.query(IpoCompany).filter(IpoCompany.ticker == "SOLARGRID").first()
        assert comp is not None
        assert comp.ipo_detail.gmp == 55.0
        assert comp.ipo_detail.subscription_total == 14.8


class TestIpoSentimentService:
    def test_lexicon_polarity(self):
        bull_score, bulls, _ = score_text_sentiment("Blockbuster QIB oversubscribed with high GMP and strong growth")
        bear_score, _, bears = score_text_sentiment("Overvalued huge OFS promoter exit and weak demand, avoid")
        assert bull_score >= 75.0
        assert "oversubscribed" in bulls
        assert bear_score <= 25.0
        assert "avoid" in bears

    def test_compute_ipo_sentiment_combines_news_and_social(self):
        news = [
            {"title": "SolarGrid IPO oversubscribed 18x on strong QIB demand", "summary": "High GMP and expansion capex", "source": "ET", "channel": "news"},
            {"title": "SolarGrid posts profit surge and debt free balance sheet", "summary": "Healthy growth outlook", "source": "Mint", "channel": "news"},
        ]
        social = [
            {"title": "Applying for SolarGrid IPO - market leader with solid growth", "summary": "Good fundamentals", "source": "r/IndianStreetBets", "upvotes": 120, "comments": 35, "channel": "social"},
        ]
        res = compute_ipo_sentiment("SolarGrid India", "SOLARGRID", news_items=news, social_items=social, use_gemini=False)
        assert res["overall_sentiment_score"] >= 65.0
        assert res["sentiment_label"] in ("BULLISH", "SLIGHTLY_BULLISH")
        assert res["news_count"] == 2
        assert res["social_count"] == 1
        assert "Google News RSS" in res["sources_used"]
        assert "r/IndianStreetBets" in res["sources_used"]

    def test_persist_sentiment_snapshot(self, mem_db):
        comp = IpoCompany(
            company_name="Test Corp",
            ticker="TESTCORP",
            sector="Technology",
            industry="Software",
            listing_date=date(2025, 6, 1),
            current_price=150.0,
        )
        mem_db.add(comp)
        mem_db.commit()

        with patch("services.ipo_sentiment_service.fetch_ipo_news", return_value=[{"title": "Test Corp beats growth estimates", "summary": "", "source": "News", "channel": "news"}]), \
             patch("services.ipo_sentiment_service.fetch_ipo_social_posts", return_value=[]):
            snap = analyze_and_store_ipo_sentiment(mem_db, comp.id, force_refresh=True)

        assert snap["company_id"] == comp.id
        assert snap["news_count"] == 1
        assert snap["overall_sentiment_score"] > 50.0


class TestIpoBuyEngine:
    def test_secondary_market_buy_percentage_and_guardrails(self):
        good_scores = {
            "final_research_score": 82.0,
            "fundamental_quality_score": 85.0,
            "business_quality_score": 80.0,
            "governance_score": 84.0,
            "valuation_score": 76.0,
            "ipo_quality_score": 78.0,
            "risk_score": 20.0,
            "confidence_score": 85.0,
            "is_critical_override": False,
        }
        good_res = compute_buy_analysis(
            company_name="Quality Co",
            ticker="QUAL",
            segment="Mainboard",
            ipo_phase="LISTED",
            issue_price=100.0,
            listing_price=115.0,
            db_current_price=102.0,
            latest_eps=5.0,
            peer_median_pe=28.0,
            scores=good_scores,
            live_quote={"current_price": 102.0, "change_percent": 1.2},
            ta_data={"setup_score": 76.0, "overall_stance": "Bullish", "rsi_14": 54.0},
            sentiment={"overall_sentiment_score": 72.0, "news_count": 4, "social_count": 3},
        )
        assert good_res["secondary_buy_pct"] >= 70.0
        assert good_res["secondary_action"] in ("STRONG BUY", "ACCUMULATE")
        assert good_res["suggested_allocation_pct"] > 0.0

        # Critical risk override must cap buy percentage <= 25%
        override_scores = {**good_scores, "is_critical_override": True}
        override_res = compute_buy_analysis(
            company_name="Risky Co",
            ticker="RISK",
            segment="Mainboard",
            ipo_phase="LISTED",
            issue_price=100.0,
            scores=override_scores,
        )
        assert override_res["secondary_buy_pct"] <= 25.0
        assert override_res["secondary_action"] == "AVOID"
        assert override_res["suggested_allocation_pct"] == 0.0

    def test_analyze_company_buy_opportunity_persistence(self, mem_db):
        comp = IpoCompany(
            company_name="Acme Renewables",
            ticker="ACMEREN",
            segment="Mainboard",
            sector="Energy",
            industry="Solar",
            listing_date=date(2025, 1, 15),
            current_price=120.0,
            market_cap=2400.0,
        )
        mem_db.add(comp)
        mem_db.flush()
        mem_db.add(IpoDetail(
            company_id=comp.id,
            listing_date=date(2025, 1, 15),
            issue_price=100.0,
            listing_price=112.0,
            issue_size_cr=600.0,
            fresh_issue_cr=500.0,
            ofs_cr=100.0,
            subscription_total=25.0,
            subscription_qib=32.0,
        ))
        for idx, fy in enumerate(["FY22", "FY23", "FY24"], start=1):
            mem_db.add(IncomeStatement(
                company_id=comp.id, period_type="annual",
                period_end_date=date(2021 + idx, 3, 31), fiscal_year=fy,
                revenue=200.0 * idx, ebitda=50.0 * idx, ebit=42.0 * idx, pat=28.0 * idx, eps=4.0 * idx
            ))
        mem_db.add(BalanceSheet(
            company_id=comp.id, period_type="annual", period_end_date=date(2024, 3, 31),
            fiscal_year="FY24", total_debt=40.0, cash_and_equivalents=60.0, equity=350.0, total_assets=500.0
        ))
        mem_db.add(CashFlowStatement(
            company_id=comp.id, period_type="annual", period_end_date=date(2024, 3, 31),
            fiscal_year="FY24", cfo=85.0, capex=20.0, fcf=65.0
        ))
        mem_db.add(Shareholding(
            company_id=comp.id, as_of_date=date(2025, 1, 15), promoter_holding=72.0, promoter_pledge=0.0
        ))
        mem_db.commit()

        with patch("services.ipo_buy_engine.get_stock_info", return_value={"current_price": 124.0, "change_percent": 1.8}), \
             patch("services.ipo_buy_engine.get_stock_ta_data", return_value={"setup_score": 72.0, "overall_stance": "Bullish", "rsi_14": 56.0}), \
             patch("services.ipo_sentiment_service.fetch_ipo_news", return_value=[{"title": "Acme Renewables wins strong growth order", "summary": "", "source": "News", "channel": "news"}]), \
             patch("services.ipo_sentiment_service.fetch_ipo_social_posts", return_value=[]):
            out = analyze_company_buy_opportunity(mem_db, comp.id, refresh_live_market=True, refresh_sentiment=True)

        assert out["analysis"]["live_price"] == 124.0
        assert out["analysis"]["return_vs_issue_pct"] == 24.0
        assert 0.0 <= out["analysis"]["secondary_buy_pct"] <= 100.0
        assert out["sentiment"]["news_count"] == 1


class TestLiveMomentumActiveSlate:
    def test_only_going_to_list_and_last_3_listed(self, mem_db):
        from services.momentum.live_momentum import evaluate_active_and_recent_momentum

        today = date.today()
        # 1 running (OPEN), 1 upcoming, 5 listed at different past dates
        items = [
            ("Open IPO", "OPEN1", today - timedelta(days=1), today + timedelta(days=1), today + timedelta(days=5)),
            ("Upcoming IPO", "UP1", today + timedelta(days=2), today + timedelta(days=5), today + timedelta(days=9)),
            ("Recent Listed 1", "REC1", today - timedelta(days=10), today - timedelta(days=7), today - timedelta(days=3)),
            ("Recent Listed 2", "REC2", today - timedelta(days=20), today - timedelta(days=17), today - timedelta(days=12)),
            ("Recent Listed 3", "REC3", today - timedelta(days=30), today - timedelta(days=27), today - timedelta(days=22)),
            ("Old Listed 4", "OLD4", today - timedelta(days=90), today - timedelta(days=87), today - timedelta(days=80)),
            ("Old Listed 5", "OLD5", today - timedelta(days=180), today - timedelta(days=177), today - timedelta(days=170)),
        ]
        for name, tick, op, cl, li in items:
            c = IpoCompany(
                company_name=name,
                ticker=tick,
                segment="Mainboard",
                sector="Technology",
                industry="Software",
                listing_date=li,
                current_price=120.0,
            )
            mem_db.add(c)
            mem_db.flush()
            mem_db.add(IpoDetail(
                company_id=c.id,
                ipo_open_date=op,
                ipo_close_date=cl,
                listing_date=li,
                issue_price=100.0,
                issue_size_cr=500.0,
                subscription_total=15.0,
                subscription_qib=20.0,
            ))
        mem_db.commit()

        res = evaluate_active_and_recent_momentum(mem_db, last_listed_limit=3, use_live_regime=False)
        tickers = [e["ticker"] for e in res["evaluations"]]
        assert res["counts"]["going_to_list"] == 2
        assert res["counts"]["running_open"] == 1
        assert res["counts"]["last_listed"] == 3
        assert len(tickers) == 5
        assert set(tickers) == {"OPEN1", "UP1", "REC1", "REC2", "REC3"}
        assert "OLD4" not in tickers
        assert "OLD5" not in tickers


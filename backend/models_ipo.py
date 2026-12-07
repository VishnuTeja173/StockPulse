# ──────────────────────────────────────────────────────────────────────
# IPO Research Platform – SQLAlchemy Models
# All tables for IPO companies, financials, scores, and data tracking
# ──────────────────────────────────────────────────────────────────────

from sqlalchemy import (
    Column, Integer, String, Float, Boolean, Text, DateTime, Date,
    ForeignKey, JSON, UniqueConstraint
)
from sqlalchemy.orm import relationship
from datetime import datetime, date
from app.db.session import Base


class IpoCompany(Base):
    """
    Master table for IPO companies.
    Stores company identity, sector, and current market data.
    """
    __tablename__ = "ipo_companies"

    id = Column(Integer, primary_key=True, index=True)
    company_name = Column(String, nullable=False, index=True)
    ticker = Column(String, nullable=False, unique=True, index=True)
    isin = Column(String, unique=True, nullable=True)
    exchange = Column(String, default="NSE")  # NSE, BSE, or BOTH
    segment = Column(String, default="Mainboard", index=True)  # Mainboard or SME
    sector = Column(String, nullable=False, index=True)
    industry = Column(String, nullable=False)
    business_description = Column(Text, nullable=True)
    listing_date = Column(Date, nullable=False)
    face_value = Column(Float, default=10.0)
    # Current snapshot (updated periodically)
    current_price = Column(Float, nullable=True)
    market_cap = Column(Float, nullable=True)  # in crores
    # Status
    is_active = Column(Boolean, default=True)
    # Provenance: dataset | curated_sme | curated_upcoming | live | sample
    source = Column(String, nullable=True, index=True)
    is_sample = Column(Boolean, nullable=False, default=False, server_default="0")
    buy_analysis_cached_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Relationships
    ipo_detail = relationship("IpoDetail", back_populates="company", uselist=False)
    income_statements = relationship("IncomeStatement", back_populates="company", order_by="IncomeStatement.period_end_date")
    balance_sheets = relationship("BalanceSheet", back_populates="company", order_by="BalanceSheet.period_end_date")
    cash_flows = relationship("CashFlowStatement", back_populates="company", order_by="CashFlowStatement.period_end_date")
    shareholdings = relationship("Shareholding", back_populates="company", order_by="Shareholding.as_of_date")
    scores = relationship("IpoScore", back_populates="company", order_by="IpoScore.calculated_at.desc()")
    score_history = relationship("ScoreHistory", back_populates="company", order_by="ScoreHistory.recorded_at")
    sentiment_snapshots = relationship("IpoSentimentSnapshot", back_populates="company", order_by="IpoSentimentSnapshot.analyzed_at.desc()")
    market_analysis = relationship("IpoMarketAnalysis", back_populates="company", uselist=False)


class IpoDetail(Base):
    """
    IPO-specific data: price band, subscription, listing performance.
    One-to-one relationship with IpoCompany.
    """
    __tablename__ = "ipo_details"

    id = Column(Integer, primary_key=True, index=True)
    company_id = Column(Integer, ForeignKey("ipo_companies.id"), unique=True, nullable=False)
    # IPO timeline
    ipo_open_date = Column(Date, nullable=True)
    ipo_close_date = Column(Date, nullable=True)
    listing_date = Column(Date, nullable=True)
    # Pricing
    price_band_low = Column(Float, nullable=True)
    price_band_high = Column(Float, nullable=True)
    issue_price = Column(Float, nullable=True)
    listing_price = Column(Float, nullable=True)
    listing_gain_loss_pct = Column(Float, nullable=True)  # (listing_price - issue_price) / issue_price * 100
    gmp = Column(Float, nullable=True)  # Grey Market Premium in INR
    listing_day_decision = Column(String, nullable=True)  # STRONG SETUP, MOMENTUM TRADE, WAIT FOR DIP, AVOID
    # Issue structure
    issue_size_cr = Column(Float, nullable=True)  # in crores
    fresh_issue_cr = Column(Float, nullable=True)
    ofs_cr = Column(Float, nullable=True)
    lot_size = Column(Integer, nullable=True)
    shares_offered = Column(Float, nullable=True)  # in lakhs
    post_issue_shares = Column(Float, nullable=True)  # in lakhs
    # Promoter holding
    promoter_holding_pre_ipo = Column(Float, nullable=True)  # percentage
    promoter_holding_post_ipo = Column(Float, nullable=True)
    # Subscription
    subscription_retail = Column(Float, nullable=True)  # times subscribed
    subscription_nii = Column(Float, nullable=True)
    subscription_qib = Column(Float, nullable=True)
    subscription_total = Column(Float, nullable=True)
    # Use of proceeds
    use_of_proceeds = Column(JSON, nullable=True)  # {"debt_repayment": 40, "capex": 30, ...}

    company = relationship("IpoCompany", back_populates="ipo_detail")


class IncomeStatement(Base):
    """
    Quarterly and annual income statement data.
    Formula documentation:
      EBITDA = Revenue - COGS - Operating Expenses (before D&A)
      EBIT = EBITDA - Depreciation
      PBT = EBIT - Finance Cost + Other Income
      PAT = PBT - Tax
      EPS = PAT / Shares Outstanding
    """
    __tablename__ = "income_statements"

    id = Column(Integer, primary_key=True, index=True)
    company_id = Column(Integer, ForeignKey("ipo_companies.id"), nullable=False)
    period_type = Column(String, nullable=False)  # "quarterly" or "annual"
    period_end_date = Column(Date, nullable=False)  # e.g., 2026-03-31
    fiscal_year = Column(String, nullable=True)  # e.g., "FY2026"
    quarter = Column(String, nullable=True)  # e.g., "Q4"
    # Income statement items (all in crores)
    revenue = Column(Float, nullable=True)
    cost_of_revenue = Column(Float, nullable=True)
    gross_profit = Column(Float, nullable=True)
    ebitda = Column(Float, nullable=True)
    depreciation = Column(Float, nullable=True)
    ebit = Column(Float, nullable=True)
    finance_cost = Column(Float, nullable=True)
    other_income = Column(Float, nullable=True)
    pbt = Column(Float, nullable=True)  # Profit Before Tax
    tax = Column(Float, nullable=True)
    pat = Column(Float, nullable=True)  # Profit After Tax
    eps = Column(Float, nullable=True)
    shares_outstanding = Column(Float, nullable=True)  # in lakhs
    # Metadata
    source = Column(String, nullable=True)
    retrieved_at = Column(DateTime, default=datetime.utcnow)

    __table_args__ = (
        UniqueConstraint('company_id', 'period_type', 'period_end_date', name='uq_income_period'),
    )

    company = relationship("IpoCompany", back_populates="income_statements")


class BalanceSheet(Base):
    """
    Quarterly and annual balance sheet data.
    Formula documentation:
      Net Worth = Total Assets - Total Liabilities = Equity
      Working Capital = Current Assets - Current Liabilities
      Net Debt = Total Debt - Cash
    """
    __tablename__ = "balance_sheets"

    id = Column(Integer, primary_key=True, index=True)
    company_id = Column(Integer, ForeignKey("ipo_companies.id"), nullable=False)
    period_type = Column(String, nullable=False)
    period_end_date = Column(Date, nullable=False)
    fiscal_year = Column(String, nullable=True)
    # Balance sheet items (all in crores)
    total_assets = Column(Float, nullable=True)
    current_assets = Column(Float, nullable=True)
    cash_and_equivalents = Column(Float, nullable=True)
    receivables = Column(Float, nullable=True)
    inventory = Column(Float, nullable=True)
    other_current_assets = Column(Float, nullable=True)
    non_current_assets = Column(Float, nullable=True)
    fixed_assets = Column(Float, nullable=True)
    total_liabilities = Column(Float, nullable=True)
    current_liabilities = Column(Float, nullable=True)
    total_debt = Column(Float, nullable=True)
    short_term_debt = Column(Float, nullable=True)
    long_term_debt = Column(Float, nullable=True)
    equity = Column(Float, nullable=True)  # Shareholders' equity / net worth
    reserves = Column(Float, nullable=True)
    # Metadata
    source = Column(String, nullable=True)
    retrieved_at = Column(DateTime, default=datetime.utcnow)

    __table_args__ = (
        UniqueConstraint('company_id', 'period_type', 'period_end_date', name='uq_balance_period'),
    )

    company = relationship("IpoCompany", back_populates="balance_sheets")


class CashFlowStatement(Base):
    """
    Quarterly and annual cash flow data.
    Formula documentation:
      FCF = CFO - Capex
      FCF Margin = FCF / Revenue
    """
    __tablename__ = "cash_flows"

    id = Column(Integer, primary_key=True, index=True)
    company_id = Column(Integer, ForeignKey("ipo_companies.id"), nullable=False)
    period_type = Column(String, nullable=False)
    period_end_date = Column(Date, nullable=False)
    fiscal_year = Column(String, nullable=True)
    # Cash flow items (all in crores)
    cfo = Column(Float, nullable=True)  # Cash Flow from Operations
    cfi = Column(Float, nullable=True)  # Cash Flow from Investing
    cff = Column(Float, nullable=True)  # Cash Flow from Financing
    capex = Column(Float, nullable=True)
    fcf = Column(Float, nullable=True)  # Free Cash Flow = CFO - Capex
    # Metadata
    source = Column(String, nullable=True)
    retrieved_at = Column(DateTime, default=datetime.utcnow)

    __table_args__ = (
        UniqueConstraint('company_id', 'period_type', 'period_end_date', name='uq_cashflow_period'),
    )

    company = relationship("IpoCompany", back_populates="cash_flows")


class Shareholding(Base):
    """
    Historical shareholding pattern data.
    Tracks promoter, public, and institutional holding over time.
    """
    __tablename__ = "shareholdings"

    id = Column(Integer, primary_key=True, index=True)
    company_id = Column(Integer, ForeignKey("ipo_companies.id"), nullable=False)
    as_of_date = Column(Date, nullable=False)
    promoter_holding = Column(Float, nullable=True)
    public_holding = Column(Float, nullable=True)
    institutional_holding = Column(Float, nullable=True)
    fii_holding = Column(Float, nullable=True)  # Foreign Institutional
    dii_holding = Column(Float, nullable=True)  # Domestic Institutional
    promoter_pledge = Column(Float, nullable=True)  # % of promoter shares pledged
    source = Column(String, nullable=True)

    __table_args__ = (
        UniqueConstraint('company_id', 'as_of_date', name='uq_shareholding_date'),
    )

    company = relationship("IpoCompany", back_populates="shareholdings")


class IpoScore(Base):
    """
    Overall and component scores for a company.
    Scores range 0–100. Stores all 10 independent scores, components, and explainability.
    """
    __tablename__ = "ipo_scores"

    id = Column(Integer, primary_key=True, index=True)
    company_id = Column(Integer, ForeignKey("ipo_companies.id"), nullable=False)
    calculated_at = Column(DateTime, default=datetime.utcnow)
    scoring_model_version = Column(String, default="1.0")

    # Core scores (0–100)
    final_research_score = Column(Float, nullable=True)     # Master Final Research Score
    overall_score = Column(Float, nullable=True)            # Synced with final_research_score for backward compat
    investment_setup_score = Column(Float, nullable=True)   # Current Investment Setup Score
    fundamental_quality_score = Column(Float, nullable=True)# Fundamental Quality (50% of final)
    business_quality_score = Column(Float, nullable=True)   # Business Quality (15% of final)
    governance_score = Column(Float, nullable=True)         # Governance (10% of final)
    valuation_score = Column(Float, nullable=True)          # Valuation (15% of final)
    ipo_quality_score = Column(Float, nullable=True)        # IPO Quality (10% of final)

    # Risk & Confidence
    risk_score = Column(Float, nullable=True)               # Higher = MORE risk
    confidence_score = Column(Float, nullable=True)         # Higher = MORE confidence

    # Sub-component scores (0–100)
    growth_score = Column(Float, nullable=True)
    profitability_score = Column(Float, nullable=True)
    cash_flow_score = Column(Float, nullable=True)
    balance_sheet_score = Column(Float, nullable=True)
    moat_score = Column(Float, nullable=True)
    stability_score = Column(Float, nullable=True)

    # Classification & Overrides
    research_status = Column(String, nullable=True)
    is_critical_override = Column(Boolean, default=False)
    override_reason = Column(String, nullable=True)

    # Full explainability and details (JSON)
    positive_factors = Column(JSON, nullable=True)
    negative_factors = Column(JSON, nullable=True)
    warnings = Column(JSON, nullable=True)
    score_details = Column(JSON, nullable=True)

    company = relationship("IpoCompany", back_populates="scores")


class ScoreHistory(Base):
    """
    Tracks how a company's score changes over time with reasons and model version.
    """
    __tablename__ = "score_history"

    id = Column(Integer, primary_key=True, index=True)
    company_id = Column(Integer, ForeignKey("ipo_companies.id"), nullable=False)
    recorded_at = Column(DateTime, default=datetime.utcnow)
    scoring_model_version = Column(String, default="1.0")
    final_score = Column(Float, nullable=True)
    overall_score = Column(Float, nullable=True)
    previous_score = Column(Float, nullable=True)
    change = Column(Float, nullable=True)
    change_reasons = Column(JSON, nullable=True)  # {"positive": [...], "negative": [...]}

    company = relationship("IpoCompany", back_populates="score_history")


class DataSource(Base):
    """
    Tracks the provenance of every important data point.
    Ensures data traceability and auditability.
    """
    __tablename__ = "data_sources"

    id = Column(Integer, primary_key=True, index=True)
    entity_type = Column(String, nullable=False)  # "income_statement", "balance_sheet", etc.
    entity_id = Column(Integer, nullable=False)
    source_name = Column(String, nullable=False)  # "NSE", "BSE", "SEBI", "Annual Report"
    source_url = Column(String, nullable=True)
    document_type = Column(String, nullable=True)  # "DRHP", "RHP", "Annual Report", "Quarterly Result"
    document_date = Column(Date, nullable=True)
    retrieved_at = Column(DateTime, default=datetime.utcnow)
    confidence = Column(String, default="high")  # "high", "medium", "low"


class IpoSentimentSnapshot(Base):
    """
    Aggregated news + social media sentiment snapshot for an IPO.
    """
    __tablename__ = "ipo_sentiment_snapshots"

    id = Column(Integer, primary_key=True, index=True)
    company_id = Column(Integer, ForeignKey("ipo_companies.id"), nullable=False, index=True)
    analyzed_at = Column(DateTime, default=datetime.utcnow)

    overall_sentiment_score = Column(Float, nullable=True)  # 0-100
    news_sentiment_score = Column(Float, nullable=True)     # 0-100
    social_sentiment_score = Column(Float, nullable=True)   # 0-100
    sentiment_label = Column(String, default="NEUTRAL")     # BULLISH, SLIGHTLY_BULLISH, NEUTRAL, SLIGHTLY_BEARISH, BEARISH
    buzz_level = Column(String, default="LOW")              # HIGH, MODERATE, LOW

    news_count = Column(Integer, default=0)
    social_count = Column(Integer, default=0)
    sources_used = Column(JSON, nullable=True)
    summary = Column(Text, nullable=True)
    bull_signals = Column(JSON, nullable=True)
    bear_signals = Column(JSON, nullable=True)
    sample_items = Column(JSON, nullable=True)

    company = relationship("IpoCompany", back_populates="sentiment_snapshots")


class IpoMarketAnalysis(Base):
    """
    Unified Primary + Secondary Market Buy-Percentage Analysis.
    Synthesizes Fundamentals, Live Valuation, Technicals/Momentum, and News/Social Sentiment.
    """
    __tablename__ = "ipo_market_analyses"

    id = Column(Integer, primary_key=True, index=True)
    company_id = Column(Integer, ForeignKey("ipo_companies.id"), unique=True, nullable=False, index=True)
    analyzed_at = Column(DateTime, default=datetime.utcnow)

    ipo_phase = Column(String, default="LISTED")  # OPEN, UPCOMING, LISTING_TODAY, LISTED
    live_price = Column(Float, nullable=True)
    price_change_pct = Column(Float, nullable=True)
    return_vs_issue_pct = Column(Float, nullable=True)
    return_vs_listing_pct = Column(Float, nullable=True)
    live_pe = Column(Float, nullable=True)

    technical_score = Column(Float, nullable=True)
    technical_stance = Column(String, nullable=True)
    rsi_14 = Column(Float, nullable=True)

    fundamental_component = Column(Float, nullable=True)
    valuation_component = Column(Float, nullable=True)
    momentum_component = Column(Float, nullable=True)
    sentiment_component = Column(Float, nullable=True)

    primary_buy_pct = Column(Float, nullable=True)
    secondary_buy_pct = Column(Float, nullable=True)
    buy_percentage = Column(Float, nullable=True)  # Hero % for current phase
    action_label = Column(String, nullable=True)
    secondary_action = Column(String, nullable=True)
    suggested_allocation_pct = Column(Float, nullable=True)

    entry_strategy = Column(Text, nullable=True)
    reasons_for = Column(JSON, nullable=True)
    reasons_against = Column(JSON, nullable=True)
    details = Column(JSON, nullable=True)

    company = relationship("IpoCompany", back_populates="market_analysis")

"""Core ORM models: users, holdings, watchlist, alerts, notifications, trading and jobs.

IPO research tables live in models_ipo.py.
"""
from sqlalchemy import JSON, Boolean, Column, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import relationship

from app.core.timeutil import utcnow
from app.db.session import Base


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    email = Column(String, unique=True, index=True, nullable=False)
    hashed_password = Column(String, nullable=False)
    role = Column(String, nullable=False, default="user", server_default="user")
    display_name = Column(String, nullable=False, default="", server_default="")
    created_at = Column(DateTime, nullable=True, default=utcnow)
    last_login_at = Column(DateTime, nullable=True)

    watchlist = relationship("WatchlistItem", back_populates="owner", cascade="all, delete-orphan")
    holdings = relationship("PortfolioHolding", back_populates="owner", cascade="all, delete-orphan")
    alerts = relationship("AlertRule", back_populates="owner", cascade="all, delete-orphan")

    @property
    def is_admin(self) -> bool:
        return (self.role or "user") == "admin"


class WatchlistItem(Base):
    __tablename__ = "watchlist"

    id = Column(Integer, primary_key=True, index=True)
    symbol = Column(String, index=True, nullable=False)
    company_name = Column(String, nullable=False, default="")
    note = Column(String, nullable=False, default="")
    user_id = Column(Integer, ForeignKey("users.id"))

    owner = relationship("User", back_populates="watchlist")

    __table_args__ = (UniqueConstraint("user_id", "symbol", name="uq_watchlist_user_symbol"),)


class PortfolioHolding(Base):
    __tablename__ = "portfolio_holdings"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    symbol = Column(String, nullable=False)
    company_name = Column(String, nullable=False, default="")
    buy_price = Column(Float, nullable=False)
    quantity = Column(Integer, nullable=False)
    exchange = Column(String, nullable=False, default="NSE")
    owner = relationship("User", back_populates="holdings")

    __table_args__ = (UniqueConstraint("user_id", "symbol", name="uq_holding_user_symbol"),)


ALERT_TYPES = (
    "price_above", "price_below", "pct_move", "pnl_percent", "time", "opening_bell",
    "plan_stop", "plan_target", "plan_flat_by",
)


class AlertRule(Base):
    """A user alert. `target_value` is a price, a percentage, or minutes-of-day (time alerts)."""
    __tablename__ = "alert_rules"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    symbol = Column(String, nullable=False, default="")
    alert_type = Column(String, nullable=False)
    target_value = Column(Float, nullable=False, default=0.0)
    active = Column(Boolean, nullable=False, default=True)
    rearm = Column(Boolean, nullable=False, default=False, server_default="0")
    source = Column(String, nullable=False, default="manual", server_default="manual")
    note = Column(String, nullable=False, default="", server_default="")
    triggered_at = Column(DateTime, nullable=True)
    last_checked_at = Column(DateTime, nullable=True)
    last_price = Column(Float, nullable=True)
    created_at = Column(DateTime, nullable=True, default=utcnow)
    owner = relationship("User", back_populates="alerts")


# Backwards-compatible name used by older code.
PriceAlert = AlertRule


class Notification(Base):
    __tablename__ = "notifications"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    kind = Column(String, nullable=False, default="info")
    title = Column(String, nullable=False)
    body = Column(Text, nullable=False, default="")
    symbol = Column(String, nullable=True)
    link = Column(String, nullable=True)
    read_at = Column(DateTime, nullable=True, index=True)
    created_at = Column(DateTime, nullable=False, default=utcnow, index=True)


class PushSubscription(Base):
    __tablename__ = "push_subscriptions"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    endpoint = Column(Text, nullable=False, unique=True)
    keys = Column(JSON, nullable=False)
    created_at = Column(DateTime, nullable=False, default=utcnow)


class TradingSettings(Base):
    __tablename__ = "trading_settings"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, unique=True, index=True)
    account_equity_inr = Column(Float, nullable=False, default=100000.0)
    max_loss_per_trade_inr = Column(Float, nullable=False, default=1000.0)
    max_daily_loss_inr = Column(Float, nullable=False, default=3000.0)
    max_trades_per_day = Column(Integer, nullable=False, default=3)
    max_orders_per_day = Column(Integer, nullable=False, default=10, server_default="10")
    max_position_pct = Column(Float, nullable=False, default=75.0, server_default="75")
    cash_buffer_pct = Column(Float, nullable=False, default=10.0, server_default="10")
    min_order_inr = Column(Float, nullable=False, default=500.0, server_default="500")
    max_order_inr = Column(Float, nullable=False, default=75000.0, server_default="75000")
    min_reward_risk = Column(Float, nullable=False, default=1.0, server_default="1")
    no_entries_before = Column(String, nullable=False, default="09:30", server_default="09:30")
    no_entries_after = Column(String, nullable=False, default="15:00", server_default="15:00")
    flat_by = Column(String, nullable=False, default="15:15", server_default="15:15")
    blocked_symbols = Column(JSON, nullable=True)
    regime_gate = Column(Boolean, nullable=False, default=False, server_default="0")
    min_volume_x = Column(Float, nullable=False, default=0.0, server_default="0")  # 0 = no volume gate
    agent_alerts = Column(Boolean, nullable=False, default=True, server_default="1")  # trading-agent notifications


class PaperTrade(Base):
    __tablename__ = "paper_trades"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    symbol = Column(String, nullable=False, index=True)
    quantity = Column(Integer, nullable=False)
    entry_price = Column(Float, nullable=False)
    stop_price = Column(Float, nullable=False)
    target_price = Column(Float, nullable=False)
    setup = Column(String, nullable=False, default="orb", server_default="orb")
    level = Column(Float, nullable=True)
    range_minutes = Column(Integer, nullable=False, default=15)
    target_r = Column(Float, nullable=False, default=2.0)
    stop_rule = Column(String, nullable=False, default="or_mid")
    stop_pct = Column(Float, nullable=False, default=1.0)
    atr_k = Column(Float, nullable=True)
    interval = Column(String, nullable=False, default="5m")
    status = Column(String, nullable=False, default="OPEN", index=True)
    risk_fingerprint = Column(String, nullable=True)
    risk_inr = Column(Float, nullable=True)
    max_loss_inr = Column(Float, nullable=True)
    exit_price = Column(Float, nullable=True)
    exit_reason = Column(String, nullable=True)
    realized_pnl_inr = Column(Float, nullable=True)
    r_multiple = Column(Float, nullable=True)
    tm_verdict = Column(JSON, nullable=True)
    notes = Column(Text, nullable=False, default="", server_default="")
    tags = Column(JSON, nullable=True)
    created_at = Column(DateTime, nullable=False, default=utcnow, index=True)
    opened_at = Column(DateTime, nullable=True)
    closed_at = Column(DateTime, nullable=True)


class WatchedSetup(Base):
    """An ORB/level setup a user wants to be told about when it triggers."""
    __tablename__ = "watched_setups"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    symbol = Column(String, nullable=False)
    setup = Column(String, nullable=False, default="orb")
    level = Column(Float, nullable=True)
    range_minutes = Column(Integer, nullable=False, default=15)
    session_date = Column(String, nullable=False)
    status = Column(String, nullable=False, default="WATCHING")
    last_state = Column(String, nullable=True)
    created_at = Column(DateTime, nullable=False, default=utcnow)
    triggered_at = Column(DateTime, nullable=True)


class JobRun(Base):
    __tablename__ = "job_runs"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False, index=True)
    started_at = Column(DateTime, nullable=False, default=utcnow, index=True)
    finished_at = Column(DateTime, nullable=True)
    status = Column(String, nullable=False, default="RUNNING")
    message = Column(Text, nullable=False, default="")


class AgentRun(Base):
    """One pass of the trading agent or the IPO outlook (with its Claude usage, for the cost log)."""
    __tablename__ = "agent_runs"

    id = Column(Integer, primary_key=True, index=True)
    kind = Column(String, nullable=False, index=True)  # brief | review | wrap | ipo
    session_date = Column(String, nullable=False, index=True)
    started_at = Column(DateTime, nullable=False, default=utcnow)
    finished_at = Column(DateTime, nullable=True)
    status = Column(String, nullable=False, default="RUNNING")  # RUNNING | OK | SKIPPED | ERROR
    source = Column(String, nullable=False, default="rules")  # claude | rules
    model = Column(String, nullable=True)
    input_tokens = Column(Integer, nullable=False, default=0)
    output_tokens = Column(Integer, nullable=False, default=0)
    cache_read_tokens = Column(Integer, nullable=False, default=0)
    cost_usd = Column(Float, nullable=False, default=0.0)
    candidates = Column(Integer, nullable=False, default=0)
    ideas_created = Column(Integer, nullable=False, default=0)
    summary = Column(Text, nullable=False, default="")
    payload = Column(JSON, nullable=True)


class TradeIdea(Base):
    """An intraday long idea from the agent, tracked bar by bar until it resolves."""
    __tablename__ = "trade_ideas"

    id = Column(Integer, primary_key=True, index=True)
    run_id = Column(Integer, ForeignKey("agent_runs.id", ondelete="SET NULL"), nullable=True)
    session_date = Column(String, nullable=False, index=True)
    symbol = Column(String, nullable=False, index=True)
    name = Column(String, nullable=False, default="")
    # WATCHING -> ACTIVE -> TARGET1 -> (TARGET2 | STOPPED | CLOSED_EOD); or WATCHING -> EXPIRED | INVALIDATED
    status = Column(String, nullable=False, default="WATCHING", index=True)
    entry_type = Column(String, nullable=False, default="BREAKOUT")  # BREAKOUT | PULLBACK | NOW
    setup = Column(String, nullable=False, default="")
    entry = Column(Float, nullable=False)
    stop = Column(Float, nullable=False)
    target1 = Column(Float, nullable=False)
    target2 = Column(Float, nullable=True)
    valid_until = Column(String, nullable=False, default="15:00")
    confidence = Column(Integer, nullable=False, default=50)
    reward_risk = Column(Float, nullable=True)
    headline = Column(String, nullable=False, default="")
    rationale = Column(Text, nullable=False, default="")
    how_to_trade = Column(Text, nullable=False, default="")
    invalidation = Column(Text, nullable=False, default="")
    risks = Column(Text, nullable=False, default="")
    news_view = Column(Text, nullable=False, default="")
    source = Column(String, nullable=False, default="rules")  # claude | rules
    model = Column(String, nullable=True)
    evidence = Column(JSON, nullable=True)
    updates = Column(JSON, nullable=True)  # [{at, text}]
    last_price = Column(Float, nullable=True)
    high_since_entry = Column(Float, nullable=True)
    low_since_entry = Column(Float, nullable=True)
    triggered_at = Column(DateTime, nullable=True)
    exit_price = Column(Float, nullable=True)
    exit_at = Column(DateTime, nullable=True)
    exit_reason = Column(String, nullable=True)
    result_r = Column(Float, nullable=True)
    # A shadow idea broke an active lesson: never sent, but tracked so the lesson keeps being tested.
    shadow = Column(Boolean, nullable=False, default=False, server_default="0", index=True)
    created_at = Column(DateTime, nullable=False, default=utcnow, index=True)
    updated_at = Column(DateTime, nullable=False, default=utcnow, onupdate=utcnow)


class PracticeAccount(Base):
    """A virtual trading account: every user starts with ₹1,00,000 of practice money."""
    __tablename__ = "practice_accounts"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, unique=True, index=True)
    starting_cash = Column(Float, nullable=False, default=100000.0)
    cash = Column(Float, nullable=False, default=100000.0)
    reset_count = Column(Integer, nullable=False, default=0)
    created_at = Column(DateTime, nullable=False, default=utcnow)
    reset_at = Column(DateTime, nullable=True)


class PracticeOrder(Base):
    """An order in the practice account. Filled orders are the trade book."""
    __tablename__ = "practice_orders"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    symbol = Column(String, nullable=False, index=True)
    side = Column(String, nullable=False)                    # BUY | SELL
    product = Column(String, nullable=False)                 # INTRADAY | DELIVERY
    order_type = Column(String, nullable=False)              # MARKET | LIMIT | SL (stop-loss market)
    quantity = Column(Integer, nullable=False)
    limit_price = Column(Float, nullable=True)
    trigger_price = Column(Float, nullable=True)
    stop_loss = Column(Float, nullable=True)                 # bracket legs created when a BUY fills
    target = Column(Float, nullable=True)
    parent_id = Column(Integer, nullable=True, index=True)
    oco_group = Column(String, nullable=True, index=True)    # one fills -> the other is cancelled
    status = Column(String, nullable=False, default="OPEN", index=True)  # OPEN | FILLED | CANCELLED | REJECTED | EXPIRED
    session_date = Column(String, nullable=False)            # the trading day the order is valid for
    is_amo = Column(Boolean, nullable=False, default=False)  # placed while the market was closed
    fill_price = Column(Float, nullable=True)
    filled_at = Column(DateTime, nullable=True)
    charges = Column(Float, nullable=False, default=0.0)
    reserved_cash = Column(Float, nullable=False, default=0.0)  # funds held back while a BUY is open
    realized_pnl = Column(Float, nullable=True)              # gross, on SELL fills
    reason = Column(String, nullable=True)
    source = Column(String, nullable=False, default="manual")  # manual | bracket | agent | square_off | exit
    idea_id = Column(Integer, nullable=True)
    created_at = Column(DateTime, nullable=False, default=utcnow, index=True)
    updated_at = Column(DateTime, nullable=False, default=utcnow, onupdate=utcnow)


class PracticePosition(Base):
    __tablename__ = "practice_positions"
    __table_args__ = (UniqueConstraint("user_id", "symbol", "product", name="uq_practice_position"),)

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    symbol = Column(String, nullable=False)
    product = Column(String, nullable=False)
    quantity = Column(Integer, nullable=False, default=0)
    avg_price = Column(Float, nullable=False, default=0.0)
    realized_pnl = Column(Float, nullable=False, default=0.0)
    charges = Column(Float, nullable=False, default=0.0)
    opened_at = Column(DateTime, nullable=True)
    updated_at = Column(DateTime, nullable=False, default=utcnow, onupdate=utcnow)


class PracticeSnapshot(Base):
    """End-of-day account value, for the equity curve and today's P&L."""
    __tablename__ = "practice_snapshots"
    __table_args__ = (UniqueConstraint("user_id", "date", name="uq_practice_snapshot"),)

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    date = Column(String, nullable=False)
    equity = Column(Float, nullable=False)
    cash = Column(Float, nullable=False)


class AgentLesson(Base):
    """A rule the agent learned from losing trades; ACTIVE lessons block ideas that break them."""
    __tablename__ = "agent_lessons"

    id = Column(Integer, primary_key=True, index=True)
    key = Column(String, nullable=False, unique=True)
    status = Column(String, nullable=False, default="WATCHING")  # ACTIVE | WATCHING | RETIRED
    stats = Column(JSON, nullable=True)
    times_applied = Column(Integer, nullable=False, default=0)
    note = Column(Text, nullable=True)
    activated_at = Column(DateTime, nullable=True)
    updated_at = Column(DateTime, nullable=False, default=utcnow, onupdate=utcnow)


class IpoOutlook(Base):
    """A dated read on one IPO: comparable-history odds plus the written verdict."""
    __tablename__ = "ipo_outlooks"
    __table_args__ = (UniqueConstraint("company_id", "as_of_date", "stage", name="uq_ipo_outlook_day"),)

    id = Column(Integer, primary_key=True, index=True)
    company_id = Column(Integer, ForeignKey("ipo_companies.id", ondelete="CASCADE"), nullable=False, index=True)
    company_name = Column(String, nullable=False, default="")
    as_of_date = Column(String, nullable=False, index=True)
    stage = Column(String, nullable=False, default="APPLY")  # APPLY (open/upcoming) | LISTING (lists today)
    verdict = Column(String, nullable=False, default="WAIT_FOR_DATA")
    prob_listing_gain = Column(Float, nullable=True)  # % of comparable IPOs that opened above issue price
    prob_gain_10 = Column(Float, nullable=True)  # % that opened 10%+ above
    median_gain_pct = Column(Float, nullable=True)
    p25_gain_pct = Column(Float, nullable=True)
    p75_gain_pct = Column(Float, nullable=True)
    comparables_n = Column(Integer, nullable=False, default=0)
    confidence = Column(Integer, nullable=True)  # 0-100, the agent's stated confidence
    headline = Column(String, nullable=False, default="")
    summary = Column(Text, nullable=False, default="")
    plan = Column(Text, nullable=False, default="")
    risks = Column(Text, nullable=False, default="")
    source = Column(String, nullable=False, default="rules")
    details = Column(JSON, nullable=True)
    actual_listing_gain_pct = Column(Float, nullable=True)
    created_at = Column(DateTime, nullable=False, default=utcnow)
    updated_at = Column(DateTime, nullable=False, default=utcnow, onupdate=utcnow)

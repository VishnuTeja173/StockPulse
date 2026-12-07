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

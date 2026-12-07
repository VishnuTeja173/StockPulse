from sqlalchemy import Column, Integer, String, Float, ForeignKey, Boolean, DateTime, UniqueConstraint
from sqlalchemy.orm import relationship
from database import Base
from datetime import datetime

class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    email = Column(String, unique=True, index=True, nullable=False)
    hashed_password = Column(String, nullable=False)

    watchlist = relationship("WatchlistItem", back_populates="owner")
    holdings = relationship("PortfolioHolding", back_populates="owner", cascade="all, delete-orphan")
    alerts = relationship("PriceAlert", back_populates="owner", cascade="all, delete-orphan")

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


class PriceAlert(Base):
    __tablename__ = "price_alerts"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    symbol = Column(String, nullable=False)
    alert_type = Column(String, nullable=False)
    target_value = Column(Float, nullable=False)
    active = Column(Boolean, nullable=False, default=True)
    triggered_at = Column(DateTime, nullable=True)
    last_checked_at = Column(DateTime, nullable=True)
    last_price = Column(Float, nullable=True)
    owner = relationship("User", back_populates="alerts")


class TradingSettings(Base):
    __tablename__ = "trading_settings"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, unique=True, index=True)
    account_equity_inr = Column(Float, nullable=False, default=100000.0)
    max_loss_per_trade_inr = Column(Float, nullable=False, default=1000.0)
    max_daily_loss_inr = Column(Float, nullable=False, default=3000.0)
    max_trades_per_day = Column(Integer, nullable=False, default=3)


class PaperTrade(Base):
    __tablename__ = "paper_trades"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    symbol = Column(String, nullable=False, index=True)
    quantity = Column(Integer, nullable=False)
    entry_price = Column(Float, nullable=False)
    stop_price = Column(Float, nullable=False)
    target_price = Column(Float, nullable=False)
    range_minutes = Column(Integer, nullable=False, default=15)
    target_r = Column(Float, nullable=False, default=2.0)
    stop_rule = Column(String, nullable=False, default="or_low")
    stop_pct = Column(Float, nullable=False, default=1.0)
    interval = Column(String, nullable=False, default="5m")
    status = Column(String, nullable=False, default="OPEN", index=True)
    exit_price = Column(Float, nullable=True)
    exit_reason = Column(String, nullable=True)
    realized_pnl_inr = Column(Float, nullable=True)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow, index=True)
    closed_at = Column(DateTime, nullable=True)

"""Authenticated Indian-market analysis and paper-trading endpoints."""
from datetime import datetime, time, timedelta
from typing import List, Literal, Optional
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

import models
from auth import get_current_user
from database import get_db, SessionLocal
from services.india_trading_service import DATA_SOURCE, nse_universe, opening_range_setup, replay_opening_range, scan_daily_setups, scan_opening_range, scan_live_opportunities
from services.news_service import get_stock_news
from services.stock_service import get_stock_info
from services.ta_service import get_stock_ta_data
from services.ai_service import generate_technical_digest

router = APIRouter(prefix="/api/trading", tags=["India trading desk"])
IST = ZoneInfo("Asia/Kolkata")


class SettingsInput(BaseModel):
    account_equity_inr: float = Field(gt=0, le=100_000_000_000)
    max_loss_per_trade_inr: float = Field(gt=0)
    max_daily_loss_inr: float = Field(gt=0)
    max_trades_per_day: int = Field(ge=1, le=100)


class PaperTradeInput(BaseModel):
    symbol: str = Field(min_length=1, max_length=24)
    quantity: int = Field(gt=0)
    entry_price: float = Field(gt=0)
    stop_price: float = Field(gt=0)
    target_price: float = Field(gt=0)
    range_minutes: int = Field(default=15, ge=5, le=60)
    interval: Literal["1m", "5m"] = "5m"
    target_r: float = Field(default=2.0, ge=1.0, le=5.0)
    stop_rule: Literal["or_low", "or_mid", "percent"] = "or_low"
    stop_pct: float = Field(default=1.0, ge=0.1, le=20)


def _settings(db: Session, user: models.User):
    row = db.query(models.TradingSettings).filter_by(user_id=user.id).first()
    return row or models.TradingSettings(user_id=user.id, account_equity_inr=100000.0,
                                        max_loss_per_trade_inr=1000.0,
                                        max_daily_loss_inr=3000.0, max_trades_per_day=3)


def _settings_dict(row):
    return {"account_equity_inr": row.account_equity_inr, "max_loss_per_trade_inr": row.max_loss_per_trade_inr,
            "max_daily_loss_inr": row.max_daily_loss_inr, "max_trades_per_day": row.max_trades_per_day}


def _trade_dict(row):
    return {"id": row.id, "symbol": row.symbol, "exchange": "NSE", "currency": "INR",
            "quantity": row.quantity, "entry_price": row.entry_price, "stop_price": row.stop_price,
            "target_price": row.target_price, "status": row.status, "exit_price": row.exit_price,
            "exit_reason": row.exit_reason,
            "range_minutes": row.range_minutes, "interval": row.interval,
            "target_r": row.target_r, "stop_rule": row.stop_rule, "stop_pct": row.stop_pct,
            "realized_pnl_inr": row.realized_pnl_inr, "created_at": row.created_at.isoformat() + "Z",
            "closed_at": row.closed_at.isoformat() + "Z" if row.closed_at else None,
            "max_loss_inr": round((row.entry_price - row.stop_price) * row.quantity, 2)}


def _validate_paper_order(body: PaperTradeInput, db: Session, user: models.User) -> str:
    symbol = body.symbol.strip().upper().removesuffix(".NS")
    if body.stop_price >= body.entry_price:
        raise HTTPException(status_code=400, detail="Long-only paper trades require stop below entry")
    if body.target_price <= body.entry_price:
        raise HTTPException(status_code=400, detail="Target must be above entry")
    if body.range_minutes not in (5, 10, 15, 20, 30, 45, 60):
        raise HTTPException(status_code=400, detail="Unsupported opening-range length")
    try:
        setup = opening_range_setup(symbol, range_minutes=body.range_minutes, interval=body.interval, stop_rule=body.stop_rule,
                                    target_r=body.target_r, stop_pct=body.stop_pct)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Cannot validate a current NSE setup: {exc}")
    if setup.get("status") != "BREAKOUT" or not setup.get("actionable"):
        raise HTTPException(status_code=409, detail="A paper entry requires a current-session completed opening-range breakout")
    if abs(body.entry_price - float(setup["entry_price"])) / float(setup["entry_price"]) > 0.01:
        raise HTTPException(status_code=409, detail="Entry price is more than 1% away from the latest completed breakout bar; analyze again")
    risk = (body.entry_price - body.stop_price) * body.quantity
    if (body.target_price - body.entry_price) / (body.entry_price - body.stop_price) < 1:
        raise HTTPException(status_code=400, detail="Target must provide at least 1:1 reward-to-risk")
    notional = body.entry_price * body.quantity
    settings = _settings(db, user)
    now_ist = datetime.now(IST)
    day_start_utc = now_ist.replace(hour=0, minute=0, second=0, microsecond=0).astimezone(ZoneInfo("UTC")).replace(tzinfo=None)
    today_trades = db.query(models.PaperTrade).filter(
        models.PaperTrade.user_id == user.id,
        models.PaperTrade.created_at >= day_start_utc,
        models.PaperTrade.status.in_(["OPEN", "CLOSED"]),
    ).all()
    if len(today_trades) >= settings.max_trades_per_day:
        raise HTTPException(status_code=400, detail="Daily paper-trade count limit reached")
    realized_loss = sum(max(0, -(row.realized_pnl_inr or 0)) for row in today_trades if row.status == "CLOSED")
    open_positions = db.query(models.PaperTrade).filter_by(user_id=user.id, status="OPEN").all()
    open_risk = sum((row.entry_price - row.stop_price) * row.quantity for row in open_positions)
    open_notional = sum(row.entry_price * row.quantity for row in open_positions)
    if risk > settings.max_loss_per_trade_inr:
        raise HTTPException(status_code=400, detail=f"Risk ₹{risk:.2f} exceeds per-trade limit ₹{settings.max_loss_per_trade_inr:.2f}")
    if realized_loss + open_risk + risk > settings.max_daily_loss_inr:
        raise HTTPException(status_code=400, detail="Trade would exceed the daily loss budget")
    if open_notional + notional > settings.account_equity_inr:
        raise HTTPException(status_code=400, detail="Order plus current open positions exceeds configured paper account equity")
    return symbol


@router.get("/universe")
def get_universe(limit: int = Query(200, ge=1, le=200), current_user: models.User = Depends(get_current_user)):
    return {"exchange": "NSE", "currency": "INR", "source": "backend/nifty200.txt (DUMMY placeholders excluded)",
            "symbols": nse_universe(limit)}


@router.get("/scan")
def scan(strategy: Literal["opening_range", "daily"] = "opening_range", symbols: Optional[List[str]] = Query(None),
         limit: int = Query(30, ge=1, le=200), current_user: models.User = Depends(get_current_user)):
    try:
        if strategy == "daily":
            return scan_daily_setups(symbols, limit)
        return scan_opening_range(symbols, limit)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/live-scan")
def live_scan(limit: int = Query(200, ge=1, le=200), top: int = Query(10, ge=1, le=10),
              current_user: models.User = Depends(get_current_user)):
    """Rank indicative intraday signals for the configured NSE universe."""
    try:
        return scan_live_opportunities(limit=limit, top=top)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Intraday scan unavailable: {exc}")


@router.get("/analyze/{symbol}")
async def analyze(symbol: str, range_minutes: int = Query(15), interval: Literal["1m", "5m"] = "5m",
            stop_rule: Literal["or_low", "or_mid", "percent"] = "or_low",
            target_r: float = Query(2.0, ge=1.0, le=5.0), stop_pct: float = Query(1.0, ge=0.1, le=20),
            current_user: models.User = Depends(get_current_user)):
    try:
        setup = opening_range_setup(symbol, range_minutes=range_minutes, interval=interval,
                                    stop_rule=stop_rule, target_r=target_r, stop_pct=stop_pct)
        news = get_stock_news(symbol, symbol)
        ta_data = get_stock_ta_data(symbol, "6M")
        ai_analysis = await generate_technical_digest(symbol=ta_data.get("symbol", symbol),
                                                      company_name=ta_data.get("symbol", symbol), ta_data=ta_data)
        return {"setup": setup, "news": news, "technical_analysis": ta_data, "ai_analysis": ai_analysis,
                "exchange": "NSE", "currency": "INR", "source": DATA_SOURCE}
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Market data unavailable: {exc}")


@router.get("/backtest/{symbol}")
def backtest(symbol: str, sessions: int = Query(60, ge=1, le=60), range_minutes: int = Query(15),
             target_r: float = Query(2.0, ge=1.0, le=5.0), stop_rule: Literal["or_low", "or_mid", "percent"] = "or_low",
             stop_pct: float = Query(1.0, ge=0.1, le=20), current_user: models.User = Depends(get_current_user)):
    try:
        return replay_opening_range(symbol, sessions, range_minutes, target_r, stop_rule, stop_pct)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Historical bars unavailable: {exc}")


@router.get("/settings")
def get_settings(db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    return _settings_dict(_settings(db, user))


@router.put("/settings")
def put_settings(body: SettingsInput, db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    row = _settings(db, user)
    if row.id is None:
        db.add(row)
    for key, value in body.model_dump().items():
        setattr(row, key, value)
    db.commit()
    return _settings_dict(row)


@router.get("/paper-trades")
def list_paper_trades(status: Optional[str] = Query(None, pattern="^(PENDING|OPEN|CLOSED|CANCELLED)$"), db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    query = db.query(models.PaperTrade).filter_by(user_id=user.id)
    if status:
        query = query.filter_by(status=status)
    rows = query.order_by(models.PaperTrade.created_at.desc()).limit(200).all()
    return {"paper_only": True, "trades": [_trade_dict(row) for row in rows]}


@router.post("/paper-trades", status_code=201)
def draft_paper_trade(body: PaperTradeInput, db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    symbol = _validate_paper_order(body, db, user)
    row = models.PaperTrade(user_id=user.id, symbol=symbol, quantity=body.quantity, entry_price=body.entry_price,
                            stop_price=body.stop_price, target_price=body.target_price, status="PENDING",
                            range_minutes=body.range_minutes, target_r=body.target_r,
                            stop_rule=body.stop_rule, stop_pct=body.stop_pct, interval=body.interval)
    db.add(row)
    db.commit()
    db.refresh(row)
    return {"paper_only": True, "message": "Paper order passed the initial risk check. Review and approve it to open the simulated position.", "trade": _trade_dict(row)}


@router.post("/paper-trades/{trade_id}/approve")
def approve_paper_trade(trade_id: int, db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    row = db.query(models.PaperTrade).filter_by(id=trade_id, user_id=user.id, status="PENDING").first()
    if row is None:
        raise HTTPException(status_code=404, detail="Pending paper order not found")
    body = PaperTradeInput(symbol=row.symbol, quantity=row.quantity, entry_price=row.entry_price,
                           stop_price=row.stop_price, target_price=row.target_price,
                           range_minutes=row.range_minutes, target_r=row.target_r,
                           stop_rule=row.stop_rule, stop_pct=row.stop_pct, interval=row.interval)
    _validate_paper_order(body, db, user)
    row.status = "OPEN"
    db.commit()
    db.refresh(row)
    return {"paper_only": True, "message": "User-approved paper position opened. No broker order was sent.", "trade": _trade_dict(row)}


@router.post("/paper-trades/{trade_id}/cancel")
def cancel_paper_trade(trade_id: int, db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    row = db.query(models.PaperTrade).filter_by(id=trade_id, user_id=user.id, status="PENDING").first()
    if row is None:
        raise HTTPException(status_code=404, detail="Pending paper order not found")
    row.status = "CANCELLED"
    db.commit()
    return {"cancelled": True}


@router.post("/paper-trades/{trade_id}/close")
def close_paper_trade(trade_id: int, db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    row = db.query(models.PaperTrade).filter_by(id=trade_id, user_id=user.id, status="OPEN").first()
    if row is None:
        raise HTTPException(status_code=404, detail="Open paper position not found")
    quote = get_stock_info(row.symbol)
    price = float(quote.get("current_price") or 0)
    if price <= 0:
        raise HTTPException(status_code=502, detail="Could not get a valid market quote to close the paper position")
    row.status = "CLOSED"
    row.exit_price = round(price, 2)
    row.exit_reason = "MANUAL"
    row.realized_pnl_inr = round((price - row.entry_price) * row.quantity, 2)
    row.closed_at = datetime.utcnow()
    db.commit()
    db.refresh(row)
    return {"paper_only": True, "message": "Paper position closed at the latest available quote. No broker order was sent.", "trade": _trade_dict(row)}


@router.post("/paper-trades/monitor")
def monitor_paper_trades(db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    rows = db.query(models.PaperTrade).filter_by(user_id=user.id, status="OPEN").all()
    return _monitor_rows(db, rows)


def _monitor_rows(db: Session, rows):
    quotes, closed, errors = {}, [], []
    for row in rows:
        try:
            if row.symbol not in quotes:
                quotes[row.symbol] = get_stock_info(row.symbol)
            price = float(quotes[row.symbol].get("current_price") or 0)
            if price <= 0:
                errors.append({"symbol": row.symbol, "error": "No valid quote"})
                continue
            reason, fill = None, price
            if price <= row.stop_price:
                reason, fill = "STOP", min(price, row.stop_price)
            elif price >= row.target_price:
                reason, fill = "TARGET", row.target_price
            if reason:
                exit_price = round(fill, 2)
                pnl = round((exit_price - row.entry_price) * row.quantity, 2)
                changed = db.query(models.PaperTrade).filter_by(id=row.id, status="OPEN").update(
                    {"status": "CLOSED", "exit_price": exit_price, "exit_reason": reason,
                     "realized_pnl_inr": pnl, "closed_at": datetime.utcnow()},
                    synchronize_session=False,
                )
                if changed:
                    closed.append({"id": row.id, "symbol": row.symbol, "reason": reason, "exit_price": exit_price,
                                   "realized_pnl_inr": pnl})
        except Exception as exc:
            errors.append({"symbol": row.symbol, "error": str(exc)})
    db.commit()
    return {"paper_only": True, "monitored": len(rows), "closed": closed, "errors": errors,
            "warning": "Quote-based simulation only; gaps, slippage, fees, taxes and execution quality are not modeled."}


def monitor_all_open_paper_trades():
    """Server-side stop/target polling, independent of whether the desk page is open."""
    db = SessionLocal()
    try:
        rows = db.query(models.PaperTrade).filter_by(status="OPEN").all()
        return _monitor_rows(db, rows)
    finally:
        db.close()

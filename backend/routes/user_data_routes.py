"""Authenticated CRUD for user-owned holdings and price alerts."""
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

import models
from auth import get_current_user
from database import get_db
from services.stock_service import get_stock_info

router = APIRouter(prefix="/user", tags=["user data"])


class HoldingInput(BaseModel):
    symbol: str = Field(min_length=1, max_length=24)
    company_name: str = ""
    buy_price: float = Field(gt=0)
    quantity: int = Field(gt=0)
    exchange: str = "NSE"


class WatchlistInput(BaseModel):
    symbol: str = Field(min_length=1, max_length=24)
    company_name: str = ""
    note: str = ""


class AlertInput(BaseModel):
    symbol: str = Field(min_length=1, max_length=24)
    alert_type: Literal["price_above", "price_below", "pnl_percent"]
    target_value: float


def _symbol(value: str) -> str:
    return value.strip().upper()


@router.get("/portfolio")
def list_holdings(db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    return {"holdings": [
        {"symbol": h.symbol, "company_name": h.company_name, "buy_price": h.buy_price,
         "quantity": h.quantity, "exchange": h.exchange}
        for h in db.query(models.PortfolioHolding).filter_by(user_id=user.id).order_by(models.PortfolioHolding.symbol).all()
    ]}


@router.put("/portfolio/{symbol}")
def save_holding(symbol: str, body: HoldingInput, db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    symbol = _symbol(symbol)
    new_symbol = _symbol(body.symbol)
    row = db.query(models.PortfolioHolding).filter_by(user_id=user.id, symbol=symbol).first()
    if row is None:
        row = db.query(models.PortfolioHolding).filter_by(user_id=user.id, symbol=new_symbol).first()
    if row is None:
        row = models.PortfolioHolding(user_id=user.id, symbol=new_symbol)
        db.add(row)
    elif new_symbol != row.symbol and db.query(models.PortfolioHolding).filter_by(user_id=user.id, symbol=new_symbol).first():
        raise HTTPException(status_code=409, detail="A holding with the new symbol already exists")
    row.symbol = new_symbol
    row.company_name = body.company_name.strip()
    row.buy_price = body.buy_price
    row.quantity = body.quantity
    row.exchange = body.exchange.strip().upper() or "NSE"
    db.commit()
    return {"symbol": row.symbol, "company_name": row.company_name, "buy_price": row.buy_price,
            "quantity": row.quantity, "exchange": row.exchange}


@router.delete("/portfolio/{symbol}")
def delete_holding(symbol: str, db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    row = db.query(models.PortfolioHolding).filter_by(user_id=user.id, symbol=_symbol(symbol)).first()
    if row is None:
        raise HTTPException(status_code=404, detail="Holding not found")
    db.delete(row)
    db.commit()
    return {"deleted": True}


@router.get("/alerts")
def list_alerts(db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    return {"alerts": [
        {"id": a.id, "symbol": a.symbol, "type": a.alert_type, "value": a.target_value,
         "active": a.active, "triggered_at": a.triggered_at.isoformat() if a.triggered_at else None,
         "last_price": a.last_price}
        for a in db.query(models.PriceAlert).filter_by(user_id=user.id).order_by(models.PriceAlert.id.desc()).all()
    ]}


@router.post("/alerts", status_code=201)
def create_alert(body: AlertInput, db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    if body.alert_type == "pnl_percent" and body.target_value <= -100:
        raise HTTPException(status_code=400, detail="P&L target must be greater than -100%")
    symbol = _symbol(body.symbol)
    if body.alert_type == "pnl_percent" and not db.query(models.PortfolioHolding).filter_by(user_id=user.id, symbol=symbol).first():
        raise HTTPException(status_code=400, detail="P&L alerts require a saved portfolio holding")
    row = models.PriceAlert(user_id=user.id, symbol=symbol, alert_type=body.alert_type,
                            target_value=body.target_value)
    db.add(row)
    db.commit()
    db.refresh(row)
    return {"id": row.id, "symbol": row.symbol, "type": row.alert_type, "value": row.target_value,
            "active": row.active, "triggered_at": None}


@router.patch("/alerts/{alert_id}")
def toggle_alert(alert_id: int, active: bool, db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    row = db.query(models.PriceAlert).filter_by(id=alert_id, user_id=user.id).first()
    if row is None:
        raise HTTPException(status_code=404, detail="Alert not found")
    row.active = active
    if active:
        row.triggered_at = None
    db.commit()
    return {"id": row.id, "active": row.active}


@router.delete("/alerts/{alert_id}")
def delete_alert(alert_id: int, db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    row = db.query(models.PriceAlert).filter_by(id=alert_id, user_id=user.id).first()
    if row is None:
        raise HTTPException(status_code=404, detail="Alert not found")
    db.delete(row)
    db.commit()
    return {"deleted": True}


@router.post("/alerts/check")
def check_alerts(db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    """Evaluate active rules on demand; triggering is persisted and displayed in-app."""
    holdings = {h.symbol: h for h in db.query(models.PortfolioHolding).filter_by(user_id=user.id).all()}
    rows = db.query(models.PriceAlert).filter_by(user_id=user.id, active=True).all()
    checked, triggered, errors = 0, [], []
    quotes = {}
    for row in rows:
        try:
            if row.symbol not in quotes:
                quotes[row.symbol] = get_stock_info(row.symbol)
            quote = quotes[row.symbol]
            price = float(quote.get("current_price") or 0)
            if price <= 0:
                errors.append({"symbol": row.symbol, "error": "No valid live price returned"})
                continue
            row.last_price = price
            row.last_checked_at = datetime.utcnow()
            hit = price >= row.target_value if row.alert_type == "price_above" else price <= row.target_value
            if row.alert_type == "pnl_percent":
                holding = holdings.get(row.symbol)
                hit = bool(holding and (price - holding.buy_price) / holding.buy_price * 100 >= row.target_value)
            checked += 1
            if hit:
                row.triggered_at = datetime.utcnow()
                row.active = False
                triggered.append({"id": row.id, "symbol": row.symbol, "type": row.alert_type,
                                  "target": row.target_value, "price": price})
        except Exception as exc:
            errors.append({"symbol": row.symbol, "error": str(exc)})
    db.commit()
    return {"checked": checked, "triggered": triggered, "errors": errors}


@router.get("/watchlist/")
def list_watchlist(db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    rows = db.query(models.WatchlistItem).filter_by(user_id=user.id).order_by(models.WatchlistItem.symbol).all()
    return {"items": [{"symbol": r.symbol, "name": r.company_name or r.symbol, "note": r.note or ""} for r in rows]}


@router.post("/watchlist/")
def save_watchlist_item(body: WatchlistInput, db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    symbol = _symbol(body.symbol)
    row = db.query(models.WatchlistItem).filter_by(user_id=user.id, symbol=symbol).first()
    if row is None:
        row = models.WatchlistItem(user_id=user.id, symbol=symbol)
        db.add(row)
    row.company_name = body.company_name.strip()
    row.note = body.note.strip()
    db.commit()
    return {"symbol": symbol, "name": row.company_name or symbol, "note": row.note}


@router.delete("/watchlist/{symbol}")
def delete_watchlist_item(symbol: str, db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    row = db.query(models.WatchlistItem).filter_by(user_id=user.id, symbol=_symbol(symbol)).first()
    if row is None:
        raise HTTPException(status_code=404, detail="Watchlist item not found")
    db.delete(row)
    db.commit()
    return {"deleted": True}

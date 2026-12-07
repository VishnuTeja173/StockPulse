"""Holdings and watchlist CRUD (user-owned)."""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

import models
from app.core.security import get_current_user
from app.db.session import get_db
from app.market import universe

router = APIRouter(prefix="/user", tags=["portfolio"])


class HoldingInput(BaseModel):
    symbol: str = Field(min_length=1, max_length=24)
    company_name: str = Field(default="", max_length=120)
    buy_price: float = Field(gt=0)
    quantity: int = Field(gt=0)
    exchange: str = Field(default="NSE", max_length=8)


class WatchlistInput(BaseModel):
    symbol: str = Field(min_length=1, max_length=24)
    company_name: str = Field(default="", max_length=120)
    note: str = Field(default="", max_length=500)


def _symbol(value: str) -> str:
    try:
        return universe.normalize_symbol(value)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


def holding_dict(h: models.PortfolioHolding) -> dict:
    return {"symbol": h.symbol, "company_name": h.company_name or universe.company_name(h.symbol),
            "buy_price": h.buy_price, "quantity": h.quantity, "exchange": h.exchange}


@router.get("/portfolio")
def list_holdings(db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    rows = db.query(models.PortfolioHolding).filter_by(user_id=user.id).order_by(models.PortfolioHolding.symbol)
    return {"holdings": [holding_dict(h) for h in rows.all()]}


@router.put("/portfolio/{symbol}")
def save_holding(symbol: str, body: HoldingInput, db: Session = Depends(get_db),
                 user: models.User = Depends(get_current_user)):
    old_symbol, new_symbol = _symbol(symbol), _symbol(body.symbol)
    holdings = db.query(models.PortfolioHolding).filter_by(user_id=user.id)
    row = holdings.filter_by(symbol=old_symbol).first() or holdings.filter_by(symbol=new_symbol).first()
    if row is None:
        row = models.PortfolioHolding(user_id=user.id, symbol=new_symbol)
        db.add(row)
    elif new_symbol != row.symbol and holdings.filter_by(symbol=new_symbol).first():
        raise HTTPException(status_code=409, detail="A holding with the new symbol already exists")
    row.symbol = new_symbol
    row.company_name = body.company_name.strip() or universe.company_name(new_symbol)
    row.buy_price = body.buy_price
    row.quantity = body.quantity
    row.exchange = body.exchange.strip().upper() or "NSE"
    db.commit()
    return holding_dict(row)


@router.delete("/portfolio/{symbol}")
def delete_holding(symbol: str, db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    row = db.query(models.PortfolioHolding).filter_by(user_id=user.id, symbol=_symbol(symbol)).first()
    if row is None:
        raise HTTPException(status_code=404, detail="Holding not found")
    db.delete(row)
    db.commit()
    return {"deleted": True}


@router.get("/watchlist/")
def list_watchlist(db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    rows = db.query(models.WatchlistItem).filter_by(user_id=user.id).order_by(models.WatchlistItem.symbol).all()
    return {"items": [{"symbol": r.symbol, "name": r.company_name or universe.company_name(r.symbol),
                       "note": r.note or ""} for r in rows]}


@router.post("/watchlist/")
def save_watchlist_item(body: WatchlistInput, db: Session = Depends(get_db),
                        user: models.User = Depends(get_current_user)):
    symbol = _symbol(body.symbol)
    row = db.query(models.WatchlistItem).filter_by(user_id=user.id, symbol=symbol).first()
    if row is None:
        row = models.WatchlistItem(user_id=user.id, symbol=symbol)
        db.add(row)
    row.company_name = body.company_name.strip() or universe.company_name(symbol)
    row.note = body.note.strip()
    db.commit()
    return {"symbol": symbol, "name": row.company_name, "note": row.note}


@router.delete("/watchlist/{symbol}")
def delete_watchlist_item(symbol: str, db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    row = db.query(models.WatchlistItem).filter_by(user_id=user.id, symbol=_symbol(symbol)).first()
    if row is None:
        raise HTTPException(status_code=404, detail="Watchlist item not found")
    db.delete(row)
    db.commit()
    return {"deleted": True}

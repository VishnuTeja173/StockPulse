"""Practice account API: ₹1,00,000 of virtual money to trade like a real account."""
from typing import Literal, Optional

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

import models
from app.core.errors import AppError
from app.core.security import get_current_user
from app.db.session import get_db
from app.domains.practice import service
from app.market.data_provider import run_sync

router = APIRouter(prefix="/api/practice", tags=["practice"])


class OrderInput(BaseModel):
    symbol: str = Field(min_length=1, max_length=24)
    side: Literal["BUY", "SELL"]
    product: Literal["INTRADAY", "DELIVERY"] = "DELIVERY"
    order_type: Literal["MARKET", "LIMIT", "SL"] = "MARKET"
    quantity: int = Field(ge=1, le=1_000_000)
    price: Optional[float] = Field(None, gt=0)
    trigger_price: Optional[float] = Field(None, gt=0)
    stop_loss: Optional[float] = Field(None, gt=0)
    target: Optional[float] = Field(None, gt=0)


class ExitInput(BaseModel):
    symbol: str
    product: Literal["INTRADAY", "DELIVERY"]
    quantity: Optional[int] = Field(None, ge=1)


class PreviewInput(BaseModel):
    symbol: str
    side: Literal["BUY", "SELL"]
    product: Literal["INTRADAY", "DELIVERY"] = "DELIVERY"
    quantity: int = Field(ge=1)
    price: Optional[float] = Field(None, gt=0)


@router.get("/account")
async def get_account(db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    return await run_sync(service.summary, db, user)


@router.get("/orders")
def list_orders(status: Optional[Literal["open", "all"]] = Query("all"), db: Session = Depends(get_db),
                user: models.User = Depends(get_current_user)):
    return {"orders": service.orders(db, user, status)}


@router.post("/orders/preview")
async def preview(body: PreviewInput, db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    price = body.price or await run_sync(service.ltp, body.symbol)
    cost = service.charges(body.side, body.product, price, body.quantity)
    acct = service.account(db, user)
    value = price * body.quantity
    return {"price": price, "value": round(value, 2), "charges": cost,
            "required": round(value + cost["total"], 2) if body.side == "BUY" else None,
            "proceeds": round(value - cost["total"], 2) if body.side == "SELL" else None,
            "available_cash": service.available_cash(db, acct)}


@router.post("/orders", status_code=201)
async def place(body: OrderInput, db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    order = await run_sync(lambda: service.place_order(db, user, **body.model_dump()))
    return {"order": service.order_dict(order), "account": await run_sync(service.summary, db, user)}


@router.post("/orders/{order_id}/cancel")
def cancel(order_id: int, db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    return {"order": service.order_dict(service.cancel_order(db, user, order_id))}


@router.post("/positions/exit")
async def exit_position(body: ExitInput, db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    order = await run_sync(service.exit_position, db, user, body.symbol, body.product, body.quantity)
    return {"order": service.order_dict(order), "account": await run_sync(service.summary, db, user)}


@router.get("/history")
def get_history(db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    return service.history(db, user)


@router.post("/reset")
def reset(db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    """Start over with ₹1,00,000: clears orders, positions and history."""
    return service.reset(db, user)


@router.post("/from-idea/{idea_id}", status_code=201)
async def from_idea(idea_id: int, db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    idea = db.get(models.TradeIdea, idea_id)
    if idea is None:
        raise AppError("Idea not found", 404, "not_found")
    orders = await run_sync(service.order_from_idea, db, user, idea)
    return {"order": service.order_dict(orders[0]), "orders": [service.order_dict(o) for o in orders],
            "account": await run_sync(service.summary, db, user)}

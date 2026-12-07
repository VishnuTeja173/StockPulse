"""AI morning digest for the user's saved holdings."""
from typing import List, Optional

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

import models
from app.core.security import get_current_user
from app.db.session import get_db
from app.domains.digest.service import cached_digest
from app.market.data_provider import run_sync

router = APIRouter(tags=["digest"])


class Stock(BaseModel):
    symbol: str
    company_name: Optional[str] = ""
    buy_price: float
    quantity: int
    exchange: Optional[str] = "NSE"


class Portfolio(BaseModel):
    stocks: List[Stock] = []


def _saved(db: Session, user: models.User) -> List[dict]:
    return [{"symbol": h.symbol, "company_name": h.company_name, "buy_price": h.buy_price, "quantity": h.quantity}
            for h in db.query(models.PortfolioHolding).filter_by(user_id=user.id).all()]


@router.get("/api/v1/digest")
async def get_digest(force: bool = False, db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    return await run_sync(cached_digest, user.id, _saved(db, user), force)


@router.post("/digest")
async def post_digest(portfolio: Portfolio, db: Session = Depends(get_db),
                      user: models.User = Depends(get_current_user)):
    """Deprecated: kept for older clients. Uses the saved holdings when the body is empty."""
    holdings = [s.model_dump() for s in portfolio.stocks] or _saved(db, user)
    return await run_sync(cached_digest, user.id, holdings, False)

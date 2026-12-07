"""Alert rule CRUD; evaluation runs server-side (job `evaluate_alerts`), with a manual check."""
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, model_validator
from sqlalchemy.orm import Session

import models
from app.core.security import get_current_user
from app.core.timeutil import to_iso_utc
from app.db.session import get_db
from app.domains.alerts.service import evaluate_rules, minutes_label
from app.market import universe
from app.market.data_provider import run_sync

router = APIRouter(prefix="/user/alerts", tags=["alerts"])
ManualType = Literal["price_above", "price_below", "pct_move", "pnl_percent", "time", "opening_bell"]


class AlertInput(BaseModel):
    symbol: str = Field(default="", max_length=24)
    alert_type: ManualType
    target_value: float = 0.0
    time: Optional[str] = Field(default=None, pattern=r"^\d{2}:\d{2}$")  # for time alerts (IST)
    rearm: bool = False
    note: str = Field(default="", max_length=200)

    @model_validator(mode="after")
    def _check(self):
        if self.alert_type in ("price_above", "price_below", "pct_move", "pnl_percent") and not self.symbol.strip():
            raise ValueError("This alert type needs a symbol")
        if self.alert_type in ("price_above", "price_below") and self.target_value <= 0:
            raise ValueError("Price must be greater than zero")
        if self.alert_type == "pct_move" and not 0 < abs(self.target_value) <= 50:
            raise ValueError("Percent move must be between 0 and 50")
        if self.alert_type == "pnl_percent" and self.target_value <= -100:
            raise ValueError("P&L target must be greater than -100%")
        if self.alert_type == "time" and not self.time:
            raise ValueError("Time alerts need a time (HH:MM, IST)")
        return self


def alert_dict(a: models.AlertRule) -> dict:
    value = a.target_value
    return {"id": a.id, "symbol": a.symbol, "type": a.alert_type, "value": value,
            "display_value": minutes_label(value) if a.alert_type in ("time", "plan_flat_by") else value,
            "active": a.active, "rearm": a.rearm, "source": a.source, "note": a.note,
            "triggered_at": to_iso_utc(a.triggered_at), "last_price": a.last_price,
            "last_checked_at": to_iso_utc(a.last_checked_at), "created_at": to_iso_utc(a.created_at)}


@router.get("")
def list_alerts(db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    rows = db.query(models.AlertRule).filter_by(user_id=user.id).order_by(models.AlertRule.id.desc()).all()
    return {"alerts": [alert_dict(a) for a in rows]}


@router.post("", status_code=201)
def create_alert(body: AlertInput, db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    symbol = ""
    if body.symbol.strip():
        try:
            symbol = universe.normalize_symbol(body.symbol)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
    if body.alert_type == "pnl_percent" and not db.query(models.PortfolioHolding).filter_by(
            user_id=user.id, symbol=symbol).first():
        raise HTTPException(status_code=400, detail="P&L alerts require a saved portfolio holding")
    value = body.target_value
    if body.alert_type == "time":
        hours, minutes = (int(x) for x in body.time.split(":"))
        if not (0 <= hours < 24 and 0 <= minutes < 60):
            raise HTTPException(status_code=400, detail="Invalid time")
        value = hours * 60 + minutes
    row = models.AlertRule(user_id=user.id, symbol=symbol, alert_type=body.alert_type, target_value=value,
                           rearm=body.rearm or body.alert_type in ("time", "opening_bell"), note=body.note.strip())
    db.add(row)
    db.commit()
    db.refresh(row)
    return alert_dict(row)


@router.patch("/{alert_id}")
def toggle_alert(alert_id: int, active: bool, db: Session = Depends(get_db),
                 user: models.User = Depends(get_current_user)):
    row = db.query(models.AlertRule).filter_by(id=alert_id, user_id=user.id).first()
    if row is None:
        raise HTTPException(status_code=404, detail="Alert not found")
    row.active = active
    if active:
        row.triggered_at = None
    db.commit()
    return {"id": row.id, "active": row.active}


@router.delete("/{alert_id}")
def delete_alert(alert_id: int, db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    row = db.query(models.AlertRule).filter_by(id=alert_id, user_id=user.id).first()
    if row is None:
        raise HTTPException(status_code=404, detail="Alert not found")
    db.delete(row)
    db.commit()
    return {"deleted": True}


@router.post("/check")
async def check_alerts(db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    """Evaluate this user's active alerts now (the server also does this every 2 minutes in session)."""
    rules = db.query(models.AlertRule).filter_by(user_id=user.id, active=True).all()
    result = await run_sync(evaluate_rules, db, rules)
    db.commit()
    return result

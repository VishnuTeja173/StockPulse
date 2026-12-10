"""Trading agent API: today's desk, the track record, manual runs, paper trading an idea, alert switch."""
from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session

import models
from app.core.errors import AppError
from app.core.security import get_current_user, require_admin
from app.db.session import get_db
from app.domains.agent import engine
from app.domains.trading import service as trading_service
from app.market.data_provider import run_sync

router = APIRouter(prefix="/api/agent", tags=["agent"])


@router.get("/today")
def today(db: Session = Depends(get_db), _: models.User = Depends(get_current_user)):
    return engine.today(db)


@router.get("/track-record")
def track_record(days: int = Query(90, ge=7, le=365), db: Session = Depends(get_db),
                 _: models.User = Depends(get_current_user)):
    return engine.track_record(db, days)


@router.get("/lessons")
def get_lessons(db: Session = Depends(get_db), _: models.User = Depends(get_current_user)):
    """What the agent learned from its losing trades, and which lessons it enforces now."""
    from app.domains.agent import lessons
    return {"lessons": [lessons.lesson_dict(r) for r in lessons.ensure(db)],
            "limits": {"max_losses_per_day": lessons.MAX_LOSSES_PER_DAY,
                       "max_new_per_review": lessons.MAX_NEW_PER_REVIEW, "window_days": lessons.WINDOW_DAYS}}


@router.get("/ideas/{idea_id}")
def idea(idea_id: int, db: Session = Depends(get_db), _: models.User = Depends(get_current_user)):
    row = db.get(models.TradeIdea, idea_id)
    if row is None:
        raise AppError("Idea not found", 404, "not_found")
    return engine.idea_dict(row)


@router.post("/ideas/{idea_id}/paper", status_code=201)
async def paper_trade(idea_id: int, db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    row = db.get(models.TradeIdea, idea_id)
    if row is None:
        raise AppError("Idea not found", 404, "not_found")
    return await run_sync(trading_service.create_order_from_idea, db, user, row)


@router.post("/run")
async def run_now(kind: str = Query("review", pattern="^(review|brief|track|wrap)$"),
                  db: Session = Depends(get_db), _: models.User = Depends(require_admin)):
    """Admin: run one agent step now (a review outside market hours runs on the last session's data)."""
    fn = {"review": lambda: engine.review(db, force=True), "brief": lambda: engine.brief(db, force=True),
          "track": lambda: engine.track(db), "wrap": lambda: engine.wrap(db)}[kind]
    return await run_sync(fn)


class AlertSwitch(BaseModel):
    enabled: bool


@router.get("/alerts")
def get_alerts(db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    row = trading_service.settings_row(db, user)
    return {"enabled": bool(row.agent_alerts) if row.agent_alerts is not None else True}


@router.put("/alerts")
def put_alerts(body: AlertSwitch, db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    row = trading_service.settings_row(db, user)
    if row.id is None:
        db.add(row)
    row.agent_alerts = body.enabled
    db.commit()
    return {"enabled": body.enabled}

"""Notification inbox and Web Push subscriptions."""
from typing import Dict, List, Optional

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

import models
from app.core.config import get_settings
from app.core.security import get_current_user
from app.core.timeutil import utcnow
from app.db.session import get_db
from app.domains.notifications.service import notification_dict, push_configured

router = APIRouter(prefix="/api/v1/notifications", tags=["notifications"])


class MarkRead(BaseModel):
    ids: Optional[List[int]] = None  # None marks everything read


class PushSubscriptionIn(BaseModel):
    endpoint: str = Field(min_length=10, max_length=2000)
    keys: Dict[str, str]


@router.get("")
def list_notifications(unread_only: bool = False, limit: int = Query(50, ge=1, le=200),
                       db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    query = db.query(models.Notification).filter_by(user_id=user.id)
    if unread_only:
        query = query.filter(models.Notification.read_at.is_(None))
    rows = query.order_by(models.Notification.created_at.desc(), models.Notification.id.desc()).limit(limit).all()
    unread = db.query(models.Notification).filter_by(user_id=user.id).filter(
        models.Notification.read_at.is_(None)).count()
    return {"notifications": [notification_dict(n) for n in rows], "unread": unread}


@router.get("/unread-count")
def unread_count(db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    count = db.query(models.Notification).filter_by(user_id=user.id).filter(
        models.Notification.read_at.is_(None)).count()
    return {"unread": count}


@router.post("/read")
def mark_read(body: MarkRead, db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    query = db.query(models.Notification).filter_by(user_id=user.id).filter(models.Notification.read_at.is_(None))
    if body.ids is not None:
        query = query.filter(models.Notification.id.in_(body.ids))
    updated = query.update({"read_at": utcnow()}, synchronize_session=False)
    db.commit()
    return {"updated": updated}


@router.get("/push/config")
def push_config():
    return {"enabled": push_configured(), "public_key": get_settings().vapid_public_key or None}


@router.post("/push/subscribe")
def push_subscribe(body: PushSubscriptionIn, db: Session = Depends(get_db),
                   user: models.User = Depends(get_current_user)):
    row = db.query(models.PushSubscription).filter_by(endpoint=body.endpoint).first()
    if row is None:
        row = models.PushSubscription(user_id=user.id, endpoint=body.endpoint, keys=body.keys)
        db.add(row)
    else:
        row.user_id, row.keys = user.id, body.keys
    db.commit()
    return {"subscribed": True}


@router.post("/push/unsubscribe")
def push_unsubscribe(body: PushSubscriptionIn, db: Session = Depends(get_db),
                     user: models.User = Depends(get_current_user)):
    deleted = db.query(models.PushSubscription).filter_by(user_id=user.id, endpoint=body.endpoint).delete()
    db.commit()
    return {"unsubscribed": bool(deleted)}

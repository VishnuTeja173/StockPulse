"""Create in-app notifications and, when configured, deliver them as Web Push."""
import json
import logging
from typing import Optional

from sqlalchemy.orm import Session

import models
from app.core.config import get_settings
from app.core.timeutil import to_iso_utc

log = logging.getLogger("stockpulse.notifications")


def notification_dict(n: models.Notification) -> dict:
    return {"id": n.id, "kind": n.kind, "title": n.title, "body": n.body, "symbol": n.symbol, "link": n.link,
            "read": n.read_at is not None, "read_at": to_iso_utc(n.read_at), "created_at": to_iso_utc(n.created_at)}


def push_configured() -> bool:
    settings = get_settings()
    if not (settings.vapid_public_key and settings.vapid_private_key):
        return False
    try:
        import pywebpush  # noqa: F401
    except ImportError:
        return False
    return True


def _send_push(db: Session, user_id: int, payload: dict) -> None:
    if not push_configured():
        return
    from pywebpush import WebPushException, webpush
    settings = get_settings()
    for sub in db.query(models.PushSubscription).filter_by(user_id=user_id).all():
        try:
            webpush(subscription_info={"endpoint": sub.endpoint, "keys": sub.keys}, data=json.dumps(payload),
                    vapid_private_key=settings.vapid_private_key, vapid_claims={"sub": settings.vapid_subject},
                    timeout=10)
        except WebPushException as exc:
            status = getattr(getattr(exc, "response", None), "status_code", None)
            if status in (404, 410):  # subscription expired
                db.delete(sub)
            else:
                log.info("Web push failed for user %s: %s", user_id, status)
        except Exception as exc:
            log.info("Web push error for user %s: %s", user_id, type(exc).__name__)


def notify(db: Session, user_id: int, title: str, body: str = "", kind: str = "info",
           symbol: Optional[str] = None, link: Optional[str] = None, push: bool = True) -> models.Notification:
    """Store a notification (caller commits) and try a push delivery."""
    row = models.Notification(user_id=user_id, kind=kind, title=title[:200], body=body, symbol=symbol, link=link)
    db.add(row)
    db.flush()
    if push:
        _send_push(db, user_id, {"title": title, "body": body, "link": link or "/notifications", "id": row.id})
    return row

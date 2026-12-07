"""Admin console API: jobs, IPO data maintenance, users and environment status."""
import json
import urllib.request
from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

import models
from app.ai import gemini_client
from app.core.config import get_settings
from app.core.errors import AppError
from app.core.security import require_admin
from app.db.session import get_db
from app.domains.notifications.service import push_configured
from app.jobs import scheduler
from app.market import calendar
from app.market.data_provider import run_sync

router = APIRouter(prefix="/api/v1/admin", tags=["admin"], dependencies=[Depends(require_admin)])


class RoleInput(BaseModel):
    role: Literal["user", "admin"]


@router.get("/status")
def status(db: Session = Depends(get_db)):
    from models_ipo import IpoCompany
    settings = get_settings()
    return {
        "environment": settings.app_env,
        "database": "postgres" if settings.database_url.startswith("postgres") else "sqlite",
        "scheduler_enabled": settings.scheduler_enabled,
        "gemini_configured": gemini_client.is_configured(),
        "push_configured": push_configured(),
        "market": calendar.market_status(),
        "counts": {
            "users": db.query(models.User).count(),
            "ipo_companies": db.query(IpoCompany).count(),
            "open_paper_trades": db.query(models.PaperTrade).filter_by(status="OPEN").count(),
            "active_alerts": db.query(models.AlertRule).filter_by(active=True).count(),
        },
    }


@router.get("/jobs")
def jobs(db: Session = Depends(get_db)):
    return {"jobs": scheduler.job_status(db)}


@router.get("/jobs/{name}/runs")
def job_runs(name: str, limit: int = 20, db: Session = Depends(get_db)):
    rows = (db.query(models.JobRun).filter_by(name=name).order_by(models.JobRun.started_at.desc())
            .limit(min(max(limit, 1), 100)).all())
    return {"runs": [{"started_at": r.started_at.isoformat() + "Z",
                      "finished_at": r.finished_at.isoformat() + "Z" if r.finished_at else None,
                      "status": r.status, "message": r.message} for r in rows]}


@router.post("/jobs/{name}/run")
async def run_job_now(name: str):
    if name not in scheduler.JOB_INDEX:
        raise AppError(f"Unknown job {name}", 404, "not_found")
    return await run_sync(scheduler.run_job, name)


@router.get("/users")
def users(db: Session = Depends(get_db)):
    rows = db.query(models.User).order_by(models.User.id).all()
    return {"users": [{"id": u.id, "email": u.email, "display_name": u.display_name, "role": u.role,
                       "created_at": u.created_at.isoformat() + "Z" if u.created_at else None,
                       "last_login_at": u.last_login_at.isoformat() + "Z" if u.last_login_at else None}
                      for u in rows]}


@router.patch("/users/{user_id}/role")
def set_role(user_id: int, body: RoleInput, db: Session = Depends(get_db),
             admin: models.User = Depends(require_admin)):
    user = db.get(models.User, user_id)
    if not user:
        raise AppError("User not found", 404, "not_found")
    if user.id == admin.id and body.role != "admin":
        raise AppError("You cannot remove your own admin role", 400, "self_demotion")
    user.role = body.role
    db.commit()
    return {"id": user.id, "role": user.role}


@router.get("/tradingview/cdp-status")
def cdp_status():
    """Development only: is a local TradingView Desktop exposing CDP on port 9222?"""
    if get_settings().is_production:
        return {"cdp_available": False, "note": "CDP probing is disabled in production."}
    try:
        req = urllib.request.Request("http://localhost:9222/json/list")
        with urllib.request.urlopen(req, timeout=2) as resp:  # noqa: S310 - fixed localhost URL
            targets = json.loads(resp.read().decode("utf-8"))
    except Exception:  # noqa: BLE001
        return {"cdp_available": False, "tradingview_connected": False,
                "note": "CDP port 9222 not active."}
    tv = next((t for t in targets if t.get("type") == "page" and "tradingview" in t.get("url", "").lower()), None)
    return {"cdp_available": True, "tradingview_connected": tv is not None,
            "target_url": tv.get("url") if tv else None, "target_title": tv.get("title") if tv else None}

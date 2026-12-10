"""Background jobs (APScheduler, IST). Every run is recorded in `job_runs`.

Market-hours jobs check the NSE calendar themselves so cron triggers stay simple. On a free Render
instance the process sleeps when idle; `square_off` also runs at startup to catch up missed exits.
"""
import logging
from datetime import datetime, timedelta
from typing import Any, Callable, Dict, List, Optional

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger

import models
from app.core.timeutil import IST, utcnow
from app.db.session import SessionLocal
from app.market import calendar

log = logging.getLogger(__name__)
_scheduler: Optional[AsyncIOScheduler] = None


# ── Job bodies (synchronous; APScheduler runs them in its thread pool) ──

def _market_live(now: Optional[datetime] = None) -> bool:
    now = calendar.as_ist(now or calendar.now_ist())
    bounds = calendar.session_bounds(now.date())
    if bounds is None:
        return False
    open_at = datetime.combine(now.date(), bounds.open, tzinfo=IST)
    close_at = datetime.combine(now.date(), bounds.close, tzinfo=IST)
    return open_at - timedelta(minutes=5) <= now <= close_at + timedelta(minutes=5)


def evaluate_alerts(db) -> Dict[str, Any]:
    from app.domains.alerts.service import evaluate_all_active
    return evaluate_all_active(db)


def monitor_paper_trades(db) -> Dict[str, Any]:
    if not _market_live():
        return {"skipped": "market closed"}
    from app.domains.trading.service import monitor_all
    result = monitor_all(db)
    return {"monitored": result["monitored"], "closed": len(result["closed"]), "errors": len(result["errors"])}


def square_off(db) -> Dict[str, Any]:
    from app.domains.trading.service import square_off as run
    result = run(db)
    return {k: (len(v) if isinstance(v, list) else v) for k, v in result.items() if k != "warning"}


def check_watched_setups(db) -> Dict[str, Any]:
    if not _market_live():
        return {"skipped": "market closed"}
    from app.domains.trading.service import check_watched_setups as run
    return run(db)


def ipo_live_sync(db) -> Dict[str, Any]:
    from app.domains.ipo import ingest, service
    result = ingest.sync_live(db, analyze_top=15)
    service.invalidate()
    return {k: (v.get("status", "ok") if isinstance(v, dict) else v) for k, v in result.items()}


def ipo_sentiment_refresh(db) -> Dict[str, Any]:
    """Refresh sentiment for issues that are open/upcoming or listed in the last 30 days."""
    from app.domains.ipo import service
    from models_ipo import IpoCompany
    from services.ipo_sentiment_service import analyze_and_store_ipo_sentiment

    cutoff = (calendar.now_ist() - timedelta(days=30)).date()
    rows = (db.query(IpoCompany).filter(IpoCompany.is_sample.is_(False))
            .filter((IpoCompany.listing_date.is_(None)) | (IpoCompany.listing_date >= cutoff)).limit(25).all())
    done, failed = 0, 0
    for row in rows:
        try:
            analyze_and_store_ipo_sentiment(db, row.id, force_refresh=False)
            done += 1
        except Exception as exc:  # noqa: BLE001
            log.info("sentiment refresh failed for %s: %s", row.company_name, exc)
            failed += 1
    service.invalidate()
    return {"refreshed": done, "failed": failed}


def nse_calendar_sync(db) -> Dict[str, Any]:
    from app.market import calendar_sync
    return calendar_sync.sync()


def warm_universe_cache(db) -> Dict[str, Any]:
    if not calendar.is_trading_day(calendar.now_ist().date()):
        return {"skipped": "holiday"}
    from app.market import data_provider, universe
    symbols = universe.index_members(universe.DEFAULT_INDEX)
    quotes = data_provider.quotes(symbols)
    return {"symbols": len(symbols), "quoted": sum(1 for q in quotes.values() if q.get("current_price"))}


def _trading_day_now() -> bool:
    return calendar.is_trading_day(calendar.now_ist().date())


def agent_brief(db) -> Dict[str, Any]:
    from app.domains.agent import engine
    return engine.brief(db) if _trading_day_now() else {"skipped": "holiday"}


def agent_review(db) -> Dict[str, Any]:
    from app.core.config import get_settings
    from app.domains.agent import engine
    now = calendar.now_ist()
    minutes = get_settings().agent_review_minutes
    # The job fires every 5 minutes; review on the configured cadence counted from 09:30.
    if (now.hour * 60 + now.minute - (9 * 60 + 30)) % minutes > 2:
        return {}
    return engine.review(db, now=now)


def agent_track(db) -> Dict[str, Any]:
    from app.domains.agent import engine
    if not calendar.is_market_open():
        return {}
    return engine.track(db)


def agent_wrap(db) -> Dict[str, Any]:
    from app.domains.agent import engine
    return engine.wrap(db) if _trading_day_now() else {"skipped": "holiday"}


def ipo_outlook(db) -> Dict[str, Any]:
    from app.domains.ipo import outlook
    return outlook.run(db)


def ipo_history_refresh(db) -> Dict[str, Any]:
    from app.domains.ipo import history
    from datetime import date as _date
    return history.update(start=_date.today() - timedelta(days=60))


def practice_match(db) -> Dict[str, Any]:
    from app.domains.practice import service
    return service.match(db)


def practice_square_off(db) -> Dict[str, Any]:
    from app.domains.practice import service
    return service.square_off(db)


def practice_end_of_day(db) -> Dict[str, Any]:
    from app.domains.practice import service
    return service.end_of_day(db) if _trading_day_now() else {"skipped": "holiday"}


JOBS: List[Dict[str, Any]] = [
    {"id": "evaluate_alerts", "fn": evaluate_alerts, "trigger": IntervalTrigger(minutes=2),
     "description": "Evaluate active price/P&L/time/plan alerts"},
    {"id": "monitor_paper_trades", "fn": monitor_paper_trades, "trigger": IntervalTrigger(minutes=1),
     "description": "Close paper trades that hit stop or target"},
    {"id": "square_off", "fn": square_off,
     "trigger": CronTrigger(day_of_week="mon-fri", hour=15, minute="15,20,25", timezone=IST),
     "description": "Flat-by: close open paper positions at 15:15 IST"},
    {"id": "check_watched_setups", "fn": check_watched_setups, "trigger": IntervalTrigger(minutes=1),
     "description": "Notify when a watched ORB/level setup triggers"},
    {"id": "ipo_live_sync", "fn": ipo_live_sync, "trigger": CronTrigger(hour="8,13,18", minute=30, timezone=IST),
     "description": "Sync live/upcoming IPOs and refresh Buy %"},
    {"id": "ipo_sentiment_refresh", "fn": ipo_sentiment_refresh, "trigger": IntervalTrigger(hours=6),
     "description": "Refresh news/social sentiment for active IPOs"},
    {"id": "nse_calendar_sync", "fn": nse_calendar_sync,
     "trigger": CronTrigger(hour=7, minute=0, timezone=IST),
     "description": "Pull the official NSE holiday list (overrides bundled/tentative dates)"},
    {"id": "warm_universe_cache", "fn": warm_universe_cache,
     "trigger": CronTrigger(day_of_week="mon-fri", hour=9, minute=0, timezone=IST),
     "description": "Pre-load NIFTY 200 quotes before the open"},
    {"id": "agent_brief", "fn": agent_brief,
     "trigger": CronTrigger(day_of_week="mon-fri", hour=9, minute=20, timezone=IST),
     "description": "Trading agent: morning brief"},
    {"id": "agent_review", "fn": agent_review,
     "trigger": CronTrigger(day_of_week="mon-fri", hour="9-14", minute="*/5", timezone=IST),
     "description": "Trading agent: review new candidates (every AGENT_REVIEW_MINUTES, 09:30-14:45)"},
    {"id": "agent_track", "fn": agent_track, "trigger": IntervalTrigger(minutes=2),
     "description": "Trading agent: track open ideas (entry, targets, stop, expiry)"},
    {"id": "agent_wrap", "fn": agent_wrap,
     "trigger": CronTrigger(day_of_week="mon-fri", hour=15, minute=35, timezone=IST),
     "description": "Trading agent: end-of-day results"},
    {"id": "ipo_outlook", "fn": ipo_outlook,
     "trigger": CronTrigger(hour="8,13,18", minute=45, timezone=IST),
     "description": "IPO outlook: comparable-IPO odds and verdicts for open, upcoming and listing IPOs"},
    {"id": "practice_match", "fn": practice_match, "trigger": IntervalTrigger(minutes=1),
     "description": "Practice account: fill limit, stop-loss and after-market orders"},
    {"id": "practice_square_off", "fn": practice_square_off,
     "trigger": CronTrigger(day_of_week="mon-fri", hour=15, minute=20, timezone=IST),
     "description": "Practice account: auto square-off of intraday positions at 15:20"},
    {"id": "practice_end_of_day", "fn": practice_end_of_day,
     "trigger": CronTrigger(day_of_week="mon-fri", hour=15, minute=40, timezone=IST),
     "description": "Practice account: expire day orders and record each account's value"},
    {"id": "ipo_history_refresh", "fn": ipo_history_refresh,
     "trigger": CronTrigger(day_of_week="sat", hour=10, minute=0, timezone=IST),
     "description": "Add newly listed IPOs to the outcome history"},
]
JOB_INDEX = {job["id"]: job for job in JOBS}
# Frequent jobs only write a JobRun row when they did something or failed, to keep the table small.
_QUIET = {"evaluate_alerts", "monitor_paper_trades", "check_watched_setups", "agent_track", "agent_review",
          "practice_match"}


def run_job(name: str, fn: Optional[Callable] = None) -> Dict[str, Any]:
    fn = fn or JOB_INDEX[name]["fn"]
    db = SessionLocal()
    started = utcnow()
    status, message, result = "OK", "", {}
    try:
        result = fn(db) or {}
        message = str(result)[:2000]
    except Exception as exc:  # noqa: BLE001 - a job failure must never kill the scheduler
        db.rollback()
        status, message = "ERROR", f"{type(exc).__name__}: {exc}"[:2000]
        log.exception("job %s failed", name)
    try:
        quiet = name in _QUIET and status == "OK" and (
            "skipped" in result or not any(result.get(k) for k in ("fired", "closed", "triggered")))
        if not quiet:
            db.add(models.JobRun(name=name, started_at=started, finished_at=utcnow(), status=status,
                                 message=message))
            db.commit()
    finally:
        db.close()
    return {"name": name, "status": status, "message": message}


def job_status(db) -> List[Dict[str, Any]]:
    out = []
    for job in JOBS:
        last = (db.query(models.JobRun).filter_by(name=job["id"])
                .order_by(models.JobRun.started_at.desc()).first())
        sched = _scheduler.get_job(job["id"]) if _scheduler else None
        out.append({
            "id": job["id"], "description": job["description"],
            "next_run": sched.next_run_time.isoformat() if sched and sched.next_run_time else None,
            "last_run": None if not last else {
                "started_at": last.started_at.isoformat() + "Z", "status": last.status, "message": last.message},
        })
    return out


def start_scheduler() -> AsyncIOScheduler:
    global _scheduler
    if _scheduler is not None:
        return _scheduler
    sched = AsyncIOScheduler(timezone=IST, job_defaults={"coalesce": True, "max_instances": 1,
                                                        "misfire_grace_time": 300})
    for job in JOBS:
        sched.add_job(run_job, job["trigger"], args=[job["id"]], id=job["id"], replace_existing=True)
    sched.start()
    _scheduler = sched
    log.info("scheduler started with %d jobs", len(JOBS))
    return sched


def run_soon(name: str) -> None:
    """Queue a one-off run of a job on the scheduler's thread pool (no-op if it isn't running)."""
    if _scheduler is not None:
        _scheduler.add_job(run_job, args=[name], id=f"{name}_once", replace_existing=True)


def shutdown_scheduler() -> None:
    global _scheduler
    if _scheduler is not None:
        _scheduler.shutdown(wait=False)
        _scheduler = None

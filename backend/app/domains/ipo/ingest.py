"""One IPO ingestion pipeline: dataset CSV + curated SME/upcoming files + live NSE/InvestorGain feed.

Every step runs in its own try so one failing source never blocks the others.
"""
import logging
from typing import Any, Callable, Dict

from sqlalchemy.orm import Session

from models_ipo import IpoCompany

log = logging.getLogger(__name__)


def _step(name: str, fn: Callable[[], Any], out: Dict[str, Any]) -> None:
    try:
        out[name] = fn()
    except Exception as exc:  # noqa: BLE001 - each source is independent
        log.warning("IPO ingest step %s failed: %s", name, exc)
        out[name] = {"status": "error", "error": str(exc)[:300]}


def sync_universe(db: Session, force_refresh: bool = False) -> Dict[str, Any]:
    """Historical dataset + curated SME + curated upcoming issues."""
    from services.ipo_ingest.dataset import ingest_full_ipo_universe
    from services.ipo_ingest.sme import ingest_sme_ipo_universe
    from services.ipo_ingest.upcoming import sync_upcoming_and_dated_ipos

    out: Dict[str, Any] = {}
    _step("mainboard", lambda: ingest_full_ipo_universe(db, force_refresh=force_refresh), out)
    _step("sme", lambda: ingest_sme_ipo_universe(db, force_refresh=force_refresh), out)
    _step("upcoming", lambda: sync_upcoming_and_dated_ipos(db), out)
    return out


def sync_live(db: Session, analyze_top: int = 15, timeout: int = 8) -> Dict[str, Any]:
    """Live running/upcoming issues, then refresh Buy % for the active slate."""
    from services.ipo_buy_engine import batch_analyze_active_and_recent
    from services.live_ipo_collector import sync_live_running_ipos

    out: Dict[str, Any] = {}
    _step("live_sync", lambda: sync_live_running_ipos(db, timeout=timeout), out)
    if analyze_top > 0:
        _step("buy_analysis_batch", lambda: batch_analyze_active_and_recent(
            db, limit=analyze_top, refresh_live_market=True, refresh_sentiment=False), out)
    return out


BOOTSTRAP_JOB = "ipo_bootstrap"


def bootstrap_done(db: Session) -> bool:
    """The first full load finished once (recorded as an OK `ipo_bootstrap` job run)."""
    import models
    return db.query(models.JobRun.id).filter_by(name=BOOTSTRAP_JOB, status="OK").first() is not None


def bootstrap_ipo_data(db: Session) -> Dict[str, Any]:
    """Load the IPO universe once on a fresh database.

    The loaders upsert, so a load cut off part-way (a restart, a host timeout) simply resumes on the
    next start. It runs in the background: against a remote Postgres it is tens of thousands of
    round trips and must never hold up the API's startup."""
    from services.live_ipo_collector import sync_live_running_ipos

    out = sync_universe(db)
    _step("live_sync", lambda: sync_live_running_ipos(db, timeout=3), out)
    failed = [k for k, v in out.items() if k != "live_sync" and isinstance(v, dict) and v.get("status") == "error"]
    if failed:
        raise RuntimeError(f"IPO bootstrap steps failed: {failed}")
    return {"companies": db.query(IpoCompany.id).count(), "steps": list(out)}

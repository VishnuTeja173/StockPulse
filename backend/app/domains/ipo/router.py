"""IPO research API. Reads and per-company analysis need a login; data-mutating batch jobs are admin-only."""
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

import models
from app.core.errors import AppError
from app.core.security import get_current_user, require_admin
from app.db.session import get_db
from app.domains.ipo import ingest, service
from app.market.data_provider import run_sync

router = APIRouter(prefix="/api/ipo", tags=["ipo"])
User = models.User


# ── Reads ──────────────────────────────────────────────────────────────

@router.get("/companies")
def list_companies(
    search: Optional[str] = None, segment: Optional[str] = None, phase: Optional[str] = None,
    year: Optional[int] = None, sector: Optional[str] = None, industry: Optional[str] = None,
    min_score: Optional[float] = None,
    sort_by: str = Query("listing_date"), order: str = Query("desc", pattern="^(asc|desc)$"),
    db: Session = Depends(get_db), _: User = Depends(get_current_user),
):
    return service.list_companies(db, search=search, segment=segment, phase=phase, year=year, sector=sector,
                                  industry=industry, min_score=min_score, sort_by=sort_by, order=order)


@router.get("/companies/{company_id}")
def get_company(company_id: int, db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    return service.company_detail(db, company_id)


@router.get("/companies/{company_id}/financials")
def get_financials(company_id: int, period_type: str = Query("annual", pattern="^(annual|quarterly)$"),
                   db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    return service.financials(db, company_id, period_type)


@router.get("/companies/{company_id}/score-history")
def get_score_history(company_id: int, db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    return service.score_history(db, company_id)


@router.get("/sectors")
def list_sectors(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    return service.sectors(db)


@router.get("/stats")
def get_stats(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    return service.stats(db)


@router.get("/momentum/active")
def momentum_active(last_listed: int = Query(3, ge=0, le=20), segment: Optional[str] = None,
                    db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    from services.momentum.live_momentum import evaluate_active_and_recent_momentum
    return evaluate_active_and_recent_momentum(db, last_listed_limit=last_listed, segment=segment,
                                               use_live_regime=True)


@router.get("/momentum/benchmark")
def momentum_benchmark(_: User = Depends(get_current_user)):
    from services.momentum.benchmark import run_benchmark
    return run_benchmark()


# ── Per-company analysis (any logged-in user) ──────────────────────────

@router.get("/companies/{company_id}/sentiment")
def company_sentiment(company_id: int, force_refresh: bool = False,
                      db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    from services.ipo_sentiment_service import analyze_and_store_ipo_sentiment
    try:
        result = analyze_and_store_ipo_sentiment(db, company_id, force_refresh=force_refresh)
    except ValueError as exc:
        raise AppError(str(exc), 404, "not_found") from exc
    if force_refresh:
        service.invalidate()
    return result


@router.post("/companies/{company_id}/analyze")
def analyze_company(company_id: int, force_sentiment: bool = True,
                    db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    from services.ipo_buy_engine import analyze_company_buy_opportunity
    try:
        result = analyze_company_buy_opportunity(db, company_id, refresh_live_market=True,
                                                 refresh_sentiment=force_sentiment)
    except ValueError as exc:
        raise AppError(str(exc), 404, "not_found") from exc
    service.invalidate()
    return result


@router.post("/companies/{company_id}/backtest")
def backtest_company(company_id: int, decision_date: str = Query(..., description="YYYY-MM-DD"),
                     db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    from services.scoring.backtesting import run_point_in_time_backtest
    try:
        parsed = datetime.strptime(decision_date, "%Y-%m-%d").date()
    except ValueError as exc:
        raise AppError("decision_date must be YYYY-MM-DD", 422, "invalid_date") from exc
    try:
        return run_point_in_time_backtest(db, company_id, parsed)
    except ValueError as exc:
        raise AppError(str(exc), 400, "backtest_failed") from exc


# ── Admin-only: data maintenance and model tooling ─────────────────────

@router.post("/sync-universe")
def sync_universe(force_refresh: bool = False, db: Session = Depends(get_db), _: User = Depends(require_admin)):
    result = ingest.sync_universe(db, force_refresh=force_refresh)
    service.invalidate()
    return {"status": "success", **result}


@router.post("/sync-live")
def sync_live(analyze_top: int = Query(15, ge=0, le=50), db: Session = Depends(get_db),
              _: User = Depends(require_admin)):
    result = ingest.sync_live(db, analyze_top=analyze_top)
    service.invalidate()
    return {"status": "success", **result}


@router.post("/analyze-active")
def analyze_active(limit: int = Query(15, ge=1, le=50), force_sentiment: bool = False,
                   db: Session = Depends(get_db), _: User = Depends(require_admin)):
    from services.ipo_buy_engine import batch_analyze_active_and_recent
    result = batch_analyze_active_and_recent(db, limit=limit, refresh_live_market=True,
                                             refresh_sentiment=force_sentiment)
    service.invalidate()
    return result


@router.post("/companies/{company_id}/recalculate-score")
def recalculate_score(company_id: int, db: Session = Depends(get_db), _: User = Depends(require_admin)):
    from services.scoring_service import score_company_from_db
    try:
        result = score_company_from_db(db, company_id)
    except ValueError as exc:
        raise AppError(str(exc), 400, "scoring_failed") from exc
    service.invalidate()
    return {"status": "success", "company_id": company_id,
            "final_score": result["scores"]["final_research_score"],
            "research_status": result["research_status"], "scores": result["scores"],
            "explanations": result["explanations"]}


@router.get("/scoring/config")
def scoring_config(_: User = Depends(require_admin)):
    from services.scoring.base import get_scoring_config
    return get_scoring_config()


@router.get("/dataset/summary")
def dataset_summary(_: User = Depends(require_admin)):
    from services.ipo_dataset_trainer import IpoEvidenceResearchModel
    return IpoEvidenceResearchModel().get_dataset_summary()


@router.get("/dataset/companies/{record_id_or_name}")
def dataset_company(record_id_or_name: str, _: User = Depends(require_admin)):
    from services.ipo_dataset_trainer import IpoEvidenceResearchModel
    try:
        return IpoEvidenceResearchModel().analyze_company(record_id_or_name)
    except (ValueError, KeyError) as exc:
        raise AppError(str(exc), 404, "not_found") from exc


@router.post("/dataset/train")
async def dataset_train(_: User = Depends(require_admin)):
    from services.ipo_dataset_trainer import IpoEvidenceResearchModel
    return await run_sync(lambda: IpoEvidenceResearchModel().train_and_populate_features())


# ── Outlook: comparable-IPO odds and the written verdict ───────────────

@router.get("/outlook")
def ipo_outlook(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    from app.domains.ipo import outlook
    return outlook.latest(db)


@router.get("/outlook/track-record")
def ipo_outlook_track_record(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    from app.domains.ipo import outlook
    return outlook.track_record(db)


@router.post("/outlook/run")
async def ipo_outlook_run(use_ai: bool = True, db: Session = Depends(get_db), _: User = Depends(require_admin)):
    from app.domains.ipo import outlook
    return await run_sync(outlook.run, db, None, use_ai)

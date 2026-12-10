"""StockPulse API application factory."""
import logging
import threading
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from app.core.config import get_settings
from app.core.errors import install_error_handlers
from app.core.logging import RequestIdMiddleware, configure_logging
from app.db.session import SessionLocal, engine

log = logging.getLogger("stockpulse")
VERSION = "3.0.0"


def _start_ipo_bootstrap() -> None:
    """Load the IPO universe in a background thread unless a previous load completed."""
    from app.domains.ipo.ingest import BOOTSTRAP_JOB, bootstrap_done, bootstrap_ipo_data
    from app.jobs.scheduler import run_job

    db = SessionLocal()
    try:
        if bootstrap_done(db):
            return
    finally:
        db.close()
    log.info("IPO bootstrap: starting in the background")
    threading.Thread(target=run_job, args=(BOOTSTRAP_JOB, bootstrap_ipo_data), name="ipo-bootstrap",
                     daemon=True).start()


@asynccontextmanager
async def lifespan(app: FastAPI):
    from app.db.migrate import ensure_schema
    from app.jobs import scheduler
    from app.market.data_provider import run_sync

    settings = get_settings()
    settings.validate_for_startup()
    if settings.is_hosted and not settings.jwt_secret_key:
        log.warning("JWT_SECRET_KEY is not set on this host: using a random per-process secret, so users are "
                    "logged out on every restart. Set JWT_SECRET_KEY (and APP_ENV=production).")
    if settings.is_hosted and settings.database_url.startswith("sqlite"):
        log.warning("DATABASE_URL is SQLite on a cloud host: the disk is ephemeral and data is lost on restart. "
                    "Set DATABASE_URL to a Postgres database.")
    await run_sync(ensure_schema)
    if settings.bootstrap_ipo_data:
        await run_sync(_start_ipo_bootstrap)
    if settings.scheduler_enabled:
        scheduler.start_scheduler()
        # Catch up on exits missed while the instance was asleep.
        scheduler.run_soon("nse_calendar_sync")  # in the background: NSE can be slow from cloud hosts
        await run_sync(scheduler.run_job, "square_off")
    app.state.ready = True
    try:
        yield
    finally:
        scheduler.shutdown_scheduler()


def create_app() -> FastAPI:
    configure_logging()
    settings = get_settings()
    app = FastAPI(title="StockPulse API", version=VERSION, lifespan=lifespan)
    app.state.ready = False

    app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins, allow_credentials=True,
                       allow_methods=["*"], allow_headers=["*"])
    app.add_middleware(RequestIdMiddleware)
    install_error_handlers(app)

    from app.domains.admin.router import router as admin
    from app.domains.agent.router import router as agent
    from app.domains.practice.router import router as practice
    from app.domains.alerts.router import router as alerts
    from app.domains.auth.router import router as auth
    from app.domains.digest.router import router as digest
    from app.domains.ipo.router import router as ipo
    from app.domains.market.router import router as market
    from app.domains.notifications.router import router as notifications
    from app.domains.portfolio.router import router as portfolio
    from app.domains.research.router import router as research
    from app.domains.screener.router import router as screener
    from app.domains.trading.router import router as trading
    for router in (auth, market, portfolio, alerts, notifications, digest, screener, research, trading, agent, practice,
                   ipo, admin):
        app.include_router(router)

    @app.get("/", tags=["meta"])
    def root():
        return {"name": "StockPulse API", "version": VERSION}

    @app.get("/healthz", tags=["meta"])
    def healthz():
        return {"status": "ok"}

    @app.get("/readyz", tags=["meta"])
    def readyz():
        from app.core.errors import AppError
        try:
            with engine.connect() as conn:
                conn.execute(text("SELECT 1"))
        except Exception as exc:  # noqa: BLE001
            raise AppError("Database unavailable", 503, "not_ready") from exc
        if not app.state.ready:
            raise AppError("Starting up", 503, "not_ready")
        return {"status": "ready"}

    return app


app = create_app()

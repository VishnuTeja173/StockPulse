"""NSE intraday planning and paper trading (no broker execution)."""
import csv
import io
from typing import List, Literal, Optional

from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field, model_validator
from sqlalchemy.orm import Session

import models
from app.core.errors import AppError
from app.core.security import get_current_user
from app.db.session import get_db
from app.domains.trading import rules, scanner, service
from app.market import calendar, universe
from app.market.data_provider import run_sync
from app.market.regime import current_market_regime
from app.news.service import get_stock_news, moving_flag

router = APIRouter(prefix="/api/trading", tags=["trading"])
StopRule = Literal["or_mid", "or_low", "pct", "atr", "price", "percent"]
Setup = Literal["orb", "level"]


class SettingsInput(BaseModel):
    account_equity_inr: float = Field(gt=0, le=1e11)
    max_loss_per_trade_inr: float = Field(gt=0)
    max_daily_loss_inr: float = Field(gt=0)
    max_trades_per_day: int = Field(ge=1, le=100)
    max_orders_per_day: int = Field(default=10, ge=1, le=200)
    max_position_pct: float = Field(default=75.0, gt=0, le=100)
    cash_buffer_pct: float = Field(default=10.0, ge=0, lt=100)
    min_order_inr: float = Field(default=500.0, ge=0)
    max_order_inr: float = Field(default=75000.0, gt=0)
    min_reward_risk: float = Field(default=1.0, ge=0.1, le=10)
    no_entries_before: str = Field(default="09:30", pattern=r"^\d{2}:\d{2}$")
    no_entries_after: str = Field(default="15:00", pattern=r"^\d{2}:\d{2}$")
    flat_by: str = Field(default="15:15", pattern=r"^\d{2}:\d{2}$")
    blocked_symbols: List[str] = Field(default_factory=list, max_length=200)
    regime_gate: bool = False
    min_volume_x: float = Field(default=0.0, ge=0, le=10)


class PlanQuote(BaseModel):
    symbol: str = Field(min_length=1, max_length=24)
    entry_price: float = Field(gt=0)
    stop_price: float = Field(gt=0)
    target_price: float = Field(gt=0)

    @model_validator(mode="after")
    def _long(self):
        if not self.stop_price < self.entry_price < self.target_price:
            raise ValueError("Long only: stop < entry < target")
        return self


class SizeInput(PlanQuote):
    fresh_price: Optional[float] = Field(default=None, gt=0)


class RiskInput(PlanQuote):
    quantity: int = Field(gt=0)


class PaperTradeInput(RiskInput):
    setup: Setup = "orb"
    level: Optional[float] = Field(default=None, gt=0)
    range_minutes: int = Field(default=15, ge=5, le=60)
    interval: Literal["1m", "5m"] = "5m"
    target_r: float = Field(default=2.0, ge=0.5, le=10)
    stop_rule: StopRule = "or_mid"
    stop_pct: float = Field(default=1.0, ge=0.1, le=20)
    atr_k: Optional[float] = Field(default=None, ge=0.25, le=10)
    tm_verdict: Optional[dict] = None
    notes: str = Field(default="", max_length=4000)


class TimeMachineInput(PlanQuote):
    entry_time: Optional[str] = None  # ISO time of the trigger bar; defaults to now
    range_minutes: int = Field(default=15, ge=5, le=60)
    stop_rule: StopRule = "or_mid"
    target_r: float = Field(default=2.0, ge=0.5, le=10)
    stop_pct: float = Field(default=1.0, ge=0.1, le=20)
    atr_k: float = Field(default=1.0, ge=0.25, le=10)


class JournalUpdate(BaseModel):
    notes: Optional[str] = Field(default=None, max_length=4000)
    tags: Optional[List[str]] = Field(default=None, max_length=12)


class WatchInput(BaseModel):
    symbol: str = Field(min_length=1, max_length=24)
    setup: Setup = "orb"
    level: Optional[float] = Field(default=None, gt=0)
    range_minutes: int = Field(default=15, ge=5, le=60)


def _stop_rule(value: str) -> str:
    return rules.LEGACY_STOP_RULES.get(value, value)


@router.get("/universe")
def get_universe(index: str = universe.DEFAULT_INDEX, limit: int = Query(500, ge=1, le=500),
                 _: models.User = Depends(get_current_user)):
    members = universe.index_members(index, limit)
    if not members:
        raise AppError(f"Unknown index '{index}'")
    return {"exchange": "NSE", "currency": "INR", "index": index, "indexes": universe.index_names(),
            "symbols": members, "names": {s: universe.company_name(s) for s in members}}


@router.get("/session")
def get_session(db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    settings = service.risk_settings(db, user)
    now = calendar.now_ist()
    window = rules.session_window(now.date(), settings.window())
    return {"market": calendar.market_status(now), "entry": rules.entry_window_state(now, settings.window()),
            "window": {"no_entries_before": window.no_entries_before.strftime("%H:%M"),
                       "no_entries_after": window.no_entries_after.strftime("%H:%M"),
                       "flat_by": window.flat_by.strftime("%H:%M")} if window else None}


@router.get("/scan")
async def scan(strategy: Literal["orb", "opening_range", "daily"] = "orb", index: str = universe.DEFAULT_INDEX,
               symbols: Optional[List[str]] = Query(None), limit: int = Query(200, ge=1, le=500),
               db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    try:
        if strategy == "daily":
            return await run_sync(scanner.scan_daily, index, limit, symbols)
        return await run_sync(scanner.scan_orb, index, limit, symbols, service.risk_settings(db, user))
    except ValueError as exc:
        raise AppError(str(exc))


@router.get("/live-scan")
async def live_scan(index: str = universe.DEFAULT_INDEX, limit: int = Query(200, ge=1, le=500),
                    top: int = Query(10, ge=1, le=50), force: bool = False,
                    _: models.User = Depends(get_current_user)):
    try:
        return await run_sync(scanner.scan_live, index, limit, top, force)
    except ValueError as exc:
        raise AppError(str(exc))


@router.get("/analyze/{symbol}")
async def analyze(symbol: str, setup: Setup = "orb", level: Optional[float] = Query(None, gt=0),
                  range_minutes: int = Query(15, ge=5, le=60), interval: Literal["1m", "5m"] = "5m",
                  stop_rule: StopRule = "or_mid", stop_pct: float = Query(1.0, ge=0.1, le=20),
                  stop_price: Optional[float] = Query(None, gt=0), atr_k: float = Query(1.0, ge=0.25, le=10),
                  target_r: float = Query(2.0, ge=0.5, le=10),
                  db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    settings = service.risk_settings(db, user)
    try:
        result = await run_sync(service.analyze_setup, symbol, settings, setup=setup, level=level,
                                range_minutes=range_minutes, interval=interval, stop_rule=_stop_rule(stop_rule),
                                stop_pct=stop_pct, stop_price=stop_price, atr_k=atr_k, target_r=target_r)
    except ValueError as exc:
        raise AppError(str(exc))
    news = await run_sync(get_stock_news, result["symbol"], result.get("name", ""))
    regime = await run_sync(current_market_regime)
    now = calendar.now_ist()
    return {"setup": result, "news": news, "moving": moving_flag(result.get("change_percent")),
            "regime": {"label": regime.get("market_regime"), "score": regime.get("regime_score"),
                       "live": regime.get("live")},
            "entry_window": rules.entry_window_state(now, settings.window()),
            "fresh_price": service.fresh_price(result, now), "paper_only": True}


@router.post("/size")
def size(body: SizeInput, db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    return service.size(db, user, body.symbol, body.entry_price, body.stop_price, body.target_price, body.fresh_price)


@router.post("/risk-check")
async def risk_check(body: RiskInput, db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    order = rules.Order(universe.normalize_symbol(body.symbol), body.quantity, body.entry_price, body.stop_price,
                        body.target_price)
    return await run_sync(service.check, db, user, order)


@router.post("/timemachine")
async def time_machine(body: TimeMachineInput, db: Session = Depends(get_db),
                       user: models.User = Depends(get_current_user)):
    settings = service.risk_settings(db, user)
    return await run_sync(service.run_time_machine, body.symbol, entry=body.entry_price, stop=body.stop_price,
                          target=body.target_price, entry_time=body.entry_time, settings=settings,
                          range_minutes=body.range_minutes, stop_rule=_stop_rule(body.stop_rule),
                          target_r=body.target_r, stop_pct=body.stop_pct, atr_k=body.atr_k)


@router.get("/settings")
def get_settings(db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    return service.risk_settings(db, user).to_dict()


@router.put("/settings")
def put_settings(body: SettingsInput, db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    return service.save_settings(db, user, body.model_dump()).to_dict()


@router.get("/paper-trades")
def list_paper_trades(status: Optional[str] = Query(None, pattern="^(PENDING|OPEN|CLOSED|CANCELLED)$"),
                      db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    query = db.query(models.PaperTrade).filter_by(user_id=user.id)
    if status:
        query = query.filter_by(status=status)
    rows = query.order_by(models.PaperTrade.created_at.desc()).limit(200).all()
    return {"paper_only": True, "trades": [service.trade_dict(r) for r in rows]}


@router.post("/paper-trades", status_code=201)
async def create_paper_trade(body: PaperTradeInput, db: Session = Depends(get_db),
                             user: models.User = Depends(get_current_user)):
    return await run_sync(
        service.create_order, db, user, symbol=body.symbol, quantity=body.quantity, entry=body.entry_price,
        stop=body.stop_price, target=body.target_price, setup=body.setup, level=body.level,
        range_minutes=body.range_minutes, interval=body.interval, stop_rule=_stop_rule(body.stop_rule),
        stop_pct=body.stop_pct, atr_k=body.atr_k, target_r=body.target_r, tm_verdict=body.tm_verdict,
        notes=body.notes)


@router.post("/paper-trades/{trade_id}/approve")
async def approve(trade_id: int, db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    return await run_sync(service.approve_order, db, user, trade_id)


@router.post("/paper-trades/{trade_id}/cancel")
def cancel(trade_id: int, db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    return service.cancel_order(db, user, trade_id)


@router.post("/paper-trades/{trade_id}/close")
async def close(trade_id: int, db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    return await run_sync(service.close_trade, db, user, trade_id)


@router.patch("/paper-trades/{trade_id}/journal")
def update_journal(trade_id: int, body: JournalUpdate, db: Session = Depends(get_db),
                   user: models.User = Depends(get_current_user)):
    return service.update_journal_entry(db, user, trade_id, body.notes, body.tags)


@router.post("/paper-trades/monitor")
async def monitor(db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    rows = db.query(models.PaperTrade).filter_by(user_id=user.id, status="OPEN").all()
    return await run_sync(service.monitor, db, rows)


@router.get("/journal")
def journal(db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    return service.journal(db, user)


@router.get("/journal.csv")
def journal_csv(db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    trades = service.journal(db, user)["trades"]
    columns = ["id", "symbol", "setup", "stop_rule", "quantity", "entry_price", "stop_price", "target_price",
               "exit_price", "exit_reason", "realized_pnl_inr", "r_multiple", "opened_at", "closed_at", "notes"]
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=columns + ["tags"], extrasaction="ignore")
    writer.writeheader()
    for t in trades:
        writer.writerow({**t, "tags": ";".join(t.get("tags") or [])})
    return StreamingResponse(iter([buffer.getvalue()]), media_type="text/csv",
                             headers={"Content-Disposition": "attachment; filename=stockpulse-journal.csv"})


@router.get("/watch")
def list_watched(db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    rows = db.query(models.WatchedSetup).filter_by(user_id=user.id).order_by(models.WatchedSetup.id.desc()).limit(50)
    return {"watched": [{"id": r.id, "symbol": r.symbol, "setup": r.setup, "level": r.level,
                         "range_minutes": r.range_minutes, "session_date": r.session_date, "status": r.status,
                         "last_state": r.last_state} for r in rows.all()]}


@router.post("/watch", status_code=201)
def add_watch(body: WatchInput, db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    if body.setup == "level" and not body.level:
        raise AppError("A level watch needs a level.")
    row = service.watch_setup(db, user, body.symbol, body.setup, body.level, body.range_minutes)
    return {"id": row.id, "symbol": row.symbol, "status": row.status, "session_date": row.session_date}


@router.delete("/watch/{watch_id}")
def remove_watch(watch_id: int, db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    deleted = db.query(models.WatchedSetup).filter_by(id=watch_id, user_id=user.id).delete()
    db.commit()
    return {"deleted": bool(deleted)}

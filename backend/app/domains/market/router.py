"""Market data endpoints: quotes, charts, news, indexes, symbol search and market pulse."""
from typing import List

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field

from app.core.errors import AppError
from app.core.security import get_current_user
from app.market import calendar, data_provider, universe
from app.market.data_provider import run_sync
from app.market.regime import market_pulse
from app.news.service import get_stock_news, moving_flag

router = APIRouter(tags=["market"], dependencies=[Depends(get_current_user)])


class SymbolsBody(BaseModel):
    symbols: List[str] = Field(default_factory=list, max_length=100)


@router.get("/indexes")
def get_indexes():
    return {"indexes": {name: [f"{s}.NS" for s in members] for name, members in universe.indexes().items()}}


@router.get("/stock/info/{symbol}")
async def stock_info(symbol: str):
    try:
        clean = universe.normalize_symbol(symbol)
    except ValueError as exc:
        raise AppError(str(exc))
    result = await run_sync(data_provider.quote, clean)
    result = {**result, "company_name": universe.company_name(clean), "moving": moving_flag(result.get("change_percent"))}
    return result


@router.post("/stock/batch")
async def stock_batch(body: SymbolsBody):
    quotes = await run_sync(data_provider.quotes, body.symbols)
    return {symbol: {**q, "company_name": universe.company_name(symbol)} for symbol, q in quotes.items()}


@router.get("/stock/chart/{symbol}")
async def stock_chart(symbol: str, period: str = Query("3M", pattern="^(1W|1M|3M|6M|1Y|2Y)$")):
    return await run_sync(data_provider.chart, symbol, period)


@router.get("/news/{symbol}")
async def get_news(symbol: str, company: str = ""):
    news = await run_sync(get_stock_news, symbol, company or universe.company_name(symbol))
    return {"symbol": universe.bare_symbol(symbol), "news": news}


@router.get("/api/v1/market/search")
def search_symbols(q: str = Query(..., min_length=1, max_length=40), limit: int = Query(10, ge=1, le=25)):
    return {"results": universe.search(q, limit)}


@router.get("/api/v1/market/status")
def get_market_status():
    return calendar.market_status()


@router.get("/api/v1/market/pulse")
async def get_market_pulse():
    return await run_sync(market_pulse)


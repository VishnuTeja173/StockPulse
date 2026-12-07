"""Stock research: technical analysis plus AI technical digest and news for one symbol."""
import asyncio

from fastapi import APIRouter, Depends, Query

from app.core.errors import AppError
from app.core.security import get_current_user
from app.market import data_provider, universe
from app.market.data_provider import run_sync
from app.news.service import get_stock_news, moving_flag
from services.ai_service import generate_technical_digest_sync
from services.ta_service import get_stock_ta_data

router = APIRouter(tags=["research"], dependencies=[Depends(get_current_user)])
PERIOD = Query("6M", pattern="^(1W|1M|3M|6M|1Y|2Y)$")


def _symbol(value: str) -> str:
    try:
        return universe.normalize_symbol(value)
    except ValueError as exc:
        raise AppError(str(exc))


async def _ta_and_ai(symbol: str, period: str) -> tuple:
    ta = await run_sync(get_stock_ta_data, symbol, period)
    if ta.get("error"):
        raise AppError(f"No market data found for {symbol}", status_code=404, code="not_found")
    ai = await run_sync(generate_technical_digest_sync, ta.get("symbol", symbol),
                        universe.company_name(symbol), ta)
    return ta, ai


@router.get("/api/ta/analysis/{symbol}")
async def ta_analysis(symbol: str, period: str = PERIOD):
    ta, ai = await _ta_and_ai(_symbol(symbol), period)
    return {"success": True, "ta_data": ta, "ai_digest": ai}


@router.get("/api/v1/research/{symbol}")
async def research(symbol: str, period: str = PERIOD):
    """Everything the Stock Detail page needs in one call."""
    clean = _symbol(symbol)
    (ta, ai), quote, news = await asyncio.gather(
        _ta_and_ai(clean, period),
        run_sync(data_provider.quote, clean),
        run_sync(get_stock_news, clean, universe.company_name(clean)),
    )
    quote = {**quote, "company_name": universe.company_name(clean), "moving": moving_flag(quote.get("change_percent"))}
    return {"symbol": clean, "quote": quote, "ta_data": ta, "ai_digest": ai, "news": news,
            "source": data_provider.DATA_SOURCE}

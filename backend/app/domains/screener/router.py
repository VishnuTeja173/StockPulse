"""Moving-average convergence screener."""
from typing import List, Optional

from fastapi import APIRouter, Depends, Query

from app.core.errors import AppError
from app.core.security import get_current_user
from app.market import universe
from app.market.data_provider import run_sync
from services.screener_service import ALL_STOCKS, run_ma_convergence_screener

router = APIRouter(tags=["screener"], dependencies=[Depends(get_current_user)])


@router.get("/screener/ma-convergence")
async def ma_convergence(
    mas: List[int] = Query([20, 50, 200]),
    force: bool = False,
    tolerance_pct: float = Query(0.05, gt=0, le=0.5, description="Max spread between the MAs (0.05 = 5%)"),
    price_tolerance: Optional[float] = Query(None, gt=0, le=0.5, description="Max distance of price from the MA average; omit to skip"),
    min_price: float = Query(0.0, ge=0),
    indexes: Optional[List[str]] = Query(None),
):
    unknown = [i for i in (indexes or []) if i != ALL_STOCKS and i not in universe.indexes()]
    if unknown:
        raise AppError(f"Unknown index: {', '.join(unknown)}")
    try:
        stocks = await run_sync(run_ma_convergence_screener, ma_periods=mas, tolerance_pct=tolerance_pct,
                                price_tolerance_pct=price_tolerance, min_price=min_price, force_refresh=force,
                                indexes=indexes)
    except ValueError as exc:
        raise AppError(str(exc))
    return {"screener_results": stocks, "count": len(stocks)}

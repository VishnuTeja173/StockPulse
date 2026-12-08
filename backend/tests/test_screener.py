"""MA-convergence screener: spread rule, optional price filter and the all-stocks universe."""
import pandas as pd

import services.screener_service as screener
from app.market import universe


def _panel(monkeypatch, series):
    panel = pd.DataFrame({f"{sym}.NS": values for sym, values in series.items()})
    monkeypatch.setattr(screener, "_close_panel", lambda symbols, period, force: panel)
    monkeypatch.setattr(screener, "_symbols_for", lambda indexes: list(series))


def test_ma_spread_only_by_default(monkeypatch):
    flat_then_drop = [100.0] * 250 + [90.0]  # MAs bunched near 100, price 10% below them
    trending = [float(50 + i) for i in range(251)]  # MA20 far above MA200
    _panel(monkeypatch, {"FLAT": flat_then_drop, "TREND": trending})

    rows = screener.run_ma_convergence_screener([20, 50, 200], tolerance_pct=0.05)
    assert [r["symbol"] for r in rows] == ["FLAT"]
    assert rows[0]["diff_pct"] < 1

    # The price filter is opt-in: a 5% price band now excludes FLAT (price is ~10% below).
    assert screener.run_ma_convergence_screener([20, 50, 200], tolerance_pct=0.05, price_tolerance_pct=0.05) == []


def test_all_stocks_universe():
    assert screener._symbols_for([screener.ALL_STOCKS]) == universe.all_symbols()
    assert len(universe.all_symbols()) > len(universe.index_members("NIFTY 200"))

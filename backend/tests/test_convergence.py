"""Convergence analysis: features, checklist score, odds from the history file, verdicts and the exit rule."""
import numpy as np
import pandas as pd
import pytest

import services.screener_service as screener
from app.domains.screener import convergence


def _series(values):
    return pd.Series(values, index=pd.bdate_range("2025-01-01", periods=len(values)), dtype=float)


def _rising_base(n=300, wiggle=0.0):
    """A slow uptrend that flattens into a base: MAs converge with the price near its high."""
    rng = np.random.default_rng(1)
    up = np.linspace(80, 100, n - 60)
    base = 100 + np.linspace(0, 2, 60)
    return _series(np.r_[up, base] + rng.normal(0, wiggle, n))


def test_history_file_is_present_and_scored():
    frame = convergence.events()
    assert len(frame) > 3000 and {"ret60f", "x_ma50", "score", "bucket"} <= set(frame.columns)
    study = convergence.study()
    recent = {row["bucket"]: row["recent"] for row in study["by_score"]}
    # the checklist ranks setups: better scores were higher after 3 months more often, recently too
    assert recent["2"]["p_up_3m"] > recent["<=-1"]["p_up_3m"]


def test_features_and_checklist_for_a_healthy_base():
    a = convergence.analyze(_rising_base())
    f = a["features"]
    assert f["ma50_slope"] > 0 and f["ma200_slope"] > 0 and f["off_high"] > -10
    assert a["score"] >= 2 and all(item["ok"] for item in a["checklist"] if item["key"] != "squeezed")
    assert a["confidence"] == a["odds"]["p_up_3m"] and a["odds"]["n"] >= convergence.MIN_BUCKET
    assert a["plan"]["exit_below"] == pytest.approx(f["ma50"] * 0.99, abs=0.01)
    assert a["verdict"] in ("CONSIDER", "WATCH")


def test_a_falling_stock_is_avoided():
    values = np.r_[np.linspace(150, 100, 250), np.full(30, 100.0) + np.linspace(0, 1, 30)]
    a = convergence.analyze(_series(values))
    assert a["score"] <= 0 and a["verdict"] in ("AVOID", "WAIT")
    assert any("52-week high" in item["text"] and not item["ok"] for item in a["checklist"])


def test_position_check_says_exit_below_the_50_day_average():
    held = _rising_base()
    ok = convergence.position_check("DIXON", buy_price=95.0, close=held)
    assert ok["action"] in ("HOLD", "CAUTION") and ok["pnl_pct"] > 0
    broken = _series(np.r_[held.values, [held.iloc[-1] * 0.9]])  # one sharp close under the 50-day average
    out = convergence.position_check("DIXON", buy_price=101.0, close=broken)
    assert out["action"] == "EXIT" and out["price"] < out["exit_below"]
    assert out["loss_at_exit_pct"] < 0 and "below the exit level" in out["why"]


def test_short_history_is_refused():
    assert convergence.analyze(_series([100.0] * 150)) is None
    with pytest.raises(ValueError):
        convergence.position_check("DIXON", 100.0, close=_series([100.0] * 150))


def test_screener_rows_carry_the_analysis(monkeypatch):
    panel = pd.DataFrame({"BASE.NS": _rising_base().values})
    monkeypatch.setattr(screener, "_close_panel", lambda symbols, period, force: panel)
    monkeypatch.setattr(screener, "_symbols_for", lambda indexes: ["BASE"])
    rows = screener.run_ma_convergence_screener([20, 50, 200], tolerance_pct=0.10)
    assert rows and rows[0]["analysis"]["verdict"] in ("CONSIDER", "WATCH", "AVOID", "WAIT")
    assert rows[0]["analysis"]["plan"]["exit_below"] > 0

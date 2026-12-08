"""Trading engine rules (the day-trader skill adapted to NSE / IST)."""
from datetime import date, datetime, time, timedelta

import numpy as np
import pandas as pd
import pytest

from app.core.timeutil import IST
from app.domains.trading import journal, rules, setups, timemachine
from app.market import calendar, indicators

TRADING_DAY = date(2026, 11, 3)        # Tuesday
HOLIDAY = date(2026, 11, 10)           # NSE holiday (Diwali Balipratipada)
MUHURAT = date(2026, 11, 8)            # Sunday special session


def at(day: date, hh: int, mm: int) -> datetime:
    return datetime.combine(day, time(hh, mm), tzinfo=IST)


def bars(day: date, rows, start=time(9, 15), minutes=5) -> pd.DataFrame:
    """rows: (open, high, low, close, volume) from `start`, one per `minutes`."""
    idx = [datetime.combine(day, start, tzinfo=IST) + timedelta(minutes=minutes * i) for i in range(len(rows))]
    return pd.DataFrame(rows, columns=["Open", "High", "Low", "Close", "Volume"], index=pd.DatetimeIndex(idx))


# ---------------------------------------------------------------- calendar

def test_calendar_weekend_holiday_and_special_session():
    assert calendar.is_trading_day(TRADING_DAY)
    assert not calendar.is_trading_day(date(2026, 11, 7))          # Saturday
    assert not calendar.is_trading_day(HOLIDAY)
    assert calendar.holiday_name(HOLIDAY)
    special = calendar.session_bounds(MUHURAT)
    assert special is not None and special.special


def test_market_status_states():
    assert calendar.market_status(at(TRADING_DAY, 10, 0))["state"] == "OPEN"
    assert calendar.market_status(at(TRADING_DAY, 9, 5))["state"] == "PRE_OPEN"
    assert calendar.market_status(at(TRADING_DAY, 16, 0))["state"] == "CLOSED"
    assert calendar.market_status(at(HOLIDAY, 11, 0))["state"] == "HOLIDAY"
    assert calendar.market_status(at(date(2026, 11, 7), 11, 0))["state"] == "WEEKEND"


# ---------------------------------------------------------------- ticks and window

def test_tick_rounding_floors_stops_and_rounds_entries():
    assert rules.floor_tick(100.07) == 100.05
    assert rules.floor_tick(100.05) == 100.05
    assert rules.round_tick(100.07) == 100.05
    assert rules.round_tick(100.08) == 100.10
    assert rules.round_tick(100.075) == 100.10


@pytest.mark.parametrize("hh,mm,allowed", [(9, 20, False), (9, 30, True), (12, 0, True), (15, 0, True),
                                           (15, 1, False), (15, 20, False)])
def test_entry_window(hh, mm, allowed):
    assert rules.entry_window_state(at(TRADING_DAY, hh, mm), rules.window_from())["allowed"] is allowed


def test_entry_window_closed_on_holiday_names_it():
    state = rules.entry_window_state(at(HOLIDAY, 11, 0), rules.window_from())
    assert not state["allowed"] and "closed" in state["reason"]


def test_special_session_window_is_clipped():
    w = rules.session_window(MUHURAT, rules.window_from())
    b = calendar.session_bounds(MUHURAT)
    assert w.no_entries_before > b.open and w.flat_by < b.close


# ---------------------------------------------------------------- plan

def test_plan_or_mid_default():
    p = rules.compute_plan(101.6, or_high=101.0, or_low=99.0, target_r=2)
    assert p["stop"] == 100.0 and p["risk_per_share"] == 1.6 and p["target"] == 104.8
    assert p["stop_rule"] == "or_mid" and p["reward_risk"] == 2.0


def test_plan_stops_for_each_rule():
    assert rules.compute_plan(100, "or_low", or_high=101, or_low=98.33)["stop"] == 98.3
    assert rules.compute_plan(200, "pct", stop_pct=1.0)["stop"] == 198.0
    assert rules.compute_plan(100, "atr", atr=0.8, atr_k=1.5)["stop"] == 98.8
    assert rules.compute_plan(100, "price", stop_price=97.03)["stop"] == 97.0
    assert rules.compute_plan(200, "percent", stop_pct=1.0)["stop_rule"] == "pct"      # legacy name


def test_plan_refusals():
    with pytest.raises(rules.PlanError, match="at or above the entry"):
        rules.compute_plan(100, "price", stop_price=100.2)
    with pytest.raises(rules.PlanError, match="too tight"):
        rules.compute_plan(1000, "price", stop_price=999.9)        # 0.01% < 0.05% minimum risk
    with pytest.raises(rules.PlanError, match="opening range"):
        rules.compute_plan(100, "or_mid")
    with pytest.raises(rules.PlanError, match="Unknown stop rule"):
        rules.compute_plan(100, "trailing")


def test_atr_of_bars_uses_last_14_true_ranges():
    highs = [10 + i for i in range(20)]
    lows = [h - 1 for h in highs]
    closes = [h - 0.5 for h in highs]
    atr, used = rules.atr_of_bars(highs, lows, closes)
    assert used == 14 and atr == pytest.approx(1.5)        # gap-up each bar: |h - prev close| = 1.5


# ---------------------------------------------------------------- sizing

def test_sizing_takes_minimum_of_four_limits():
    s = rules.RiskSettings()
    out = rules.size_position(101.6, 100.0, 104.8, s)
    assert out["binding"] == "max_loss" and out["shares"] == 625
    assert out["limits"]["cash"] == int((100000 * 0.9) / 101.6)


def test_sizing_uses_fresh_price_when_higher_and_refuses_bad_rr():
    s = rules.RiskSettings(max_loss_per_trade_inr=100000, max_order_inr=10**9, max_position_pct=100,
                           cash_buffer_pct=0)
    out = rules.size_position(100, 99, 102, s, fresh_price=125)
    assert out["size_at"] == 125 and out["binding"] in ("position_cap", "cash")
    weak = rules.size_position(100, 99, 100.5, rules.RiskSettings())
    assert weak["refused"] and weak["shares"] == 0 and weak["suggested_shares"] > 0


# ---------------------------------------------------------------- risk gate

def test_risk_gate_pass_and_fingerprint_is_stable():
    order = rules.Order("RELIANCE", 600, 101.6, 100.0, 104.8)
    a = rules.risk_check(order, rules.RiskSettings(), rules.BookState(), at(TRADING_DAY, 10, 30))
    b = rules.risk_check(order, rules.RiskSettings(), rules.BookState(), at(TRADING_DAY, 14, 0))
    assert a["verdict"] == "PASS" and a["fingerprint"] == b["fingerprint"]
    c = rules.risk_check(order, rules.RiskSettings(), rules.BookState(), at(date(2026, 11, 4), 10, 30))
    assert c["fingerprint"] != a["fingerprint"]


def test_risk_gate_reports_every_block():
    s = rules.RiskSettings(blocked_symbols=["RELIANCE"], max_trades_per_day=1)
    book = rules.BookState(open_symbols=["RELIANCE"], entries_today=1, entry_max_losses_today=2900,
                           open_notional=80000)
    order = rules.Order("reliance", 700, 101.6, 100.0, 101.9)
    out = rules.risk_check(order, s, book, at(TRADING_DAY, 15, 10))
    checks = {b["check"] for b in out["blocks"]}
    assert out["verdict"] == "BLOCK"
    assert {"blocked", "loss", "reward_risk", "daily_loss", "trades", "window", "duplicate",
            "cash_buffer"} <= checks


def test_regime_gate_blocks_only_when_enabled():
    order = rules.Order("TCS", 10, 3000, 2970, 3060)
    now = at(TRADING_DAY, 11, 0)
    warn = rules.risk_check(order, rules.RiskSettings(), rules.BookState(), now, regime="STRESSED")
    assert warn["verdict"] == "PASS" and warn["warnings"]
    gated = rules.risk_check(order, rules.RiskSettings(regime_gate=True), rules.BookState(), now, regime="STRESSED")
    assert gated["verdict"] == "BLOCK"


# ---------------------------------------------------------------- setups

def _orb_session(breakout_close=101.6, n_quiet=11):
    opening = [(100, 101, 99, 100.5, 1000)] * 3                       # 09:15-09:30, OR 99-101
    quiet = [(100.5, 100.9, 100.2, 100.5, 800)] * n_quiet            # closes under 101 (wicks don't count)
    breakout = [(100.6, 101.8, 100.5, breakout_close, 2500)]
    return bars(TRADING_DAY, opening + quiet + breakout)


def test_orb_triggers_on_first_completed_close_above_range():
    frame = _orb_session()                                             # breakout bar 10:25-10:30
    out = setups.evaluate_intraday_setup(frame, at(TRADING_DAY, 10, 30), symbol="TEST")
    assert out["status"] == "TRIGGERED" and out["actionable"]
    assert out["entry_price"] == 101.6 and out["stop_price"] == 100.0 and out["target_price"] == 104.8
    assert out["volume_x"] == 2.5


def test_orb_ignores_bar_that_has_not_completed():
    out = setups.evaluate_intraday_setup(_orb_session(), at(TRADING_DAY, 10, 28), symbol="TEST")
    assert out["status"] == "WAITING" and out["distance_inr"] > 0


def test_orb_forming_and_volume_gate():
    early = setups.evaluate_intraday_setup(_orb_session(), at(TRADING_DAY, 9, 24), symbol="TEST")
    assert early["status"] == "OR_FORMING"
    gated = setups.evaluate_intraday_setup(_orb_session(), at(TRADING_DAY, 10, 30), symbol="TEST", min_volume_x=3)
    assert gated["status"] == "WAITING"


def test_level_setup_and_expiry_after_window():
    lvl = setups.evaluate_intraday_setup(_orb_session(), at(TRADING_DAY, 10, 30), symbol="TEST", setup="level",
                                         level=101.5)
    assert lvl["status"] == "TRIGGERED" and lvl["level"] == 101.5
    late = setups.evaluate_intraday_setup(_orb_session(breakout_close=100.8), at(TRADING_DAY, 15, 5),
                                          symbol="TEST")
    assert late["status"] == "EXPIRED"


def test_daily_setups_breakout_and_bull_flag():
    closes = [100.0] * 15 + [100 + i * 1.5 for i in range(1, 11)] + [115.2, 115.0, 115.4, 115.1, 117.0]
    tags, nums = setups.find_daily_setups(closes)
    assert "breakout_20d" in tags
    flag = [100.0] * 14 + [100 + i * 1.6 for i in range(1, 12)] + [117.0, 117.3, 116.9, 117.2, 117.1]
    assert "bull_flag" in setups.find_daily_setups(flag)[0]


def test_daily_oversold_and_liquidity():
    falling = [200 - i * 3 for i in range(40)]
    tags, nums = setups.find_daily_setups(falling)
    assert "oversold" in tags and nums["rsi14"] < 30
    assert setups.liquidity_ok(60, 6e7) and not setups.liquidity_ok(40, 6e7) and not setups.liquidity_ok(60, 1e7)


def test_wilder_rsi_matches_indicator_module():
    closes = [44.34, 44.09, 44.15, 43.61, 44.33, 44.83, 45.10, 45.42, 45.84, 46.08, 45.89, 46.03, 45.61,
              46.28, 46.28, 46.00, 46.03, 46.41, 46.22, 45.64]
    # StockCharts' Wilder worked example (their table rounds intermediate averages, hence abs=0.1).
    got = indicators.wilder_rsi(pd.Series(closes)).dropna().tolist()
    assert got == pytest.approx([70.53, 66.32, 66.55, 69.41, 66.36, 57.97], abs=0.1)
    assert setups._wilder(closes) == pytest.approx(indicators.last_rsi(pd.Series(closes)), abs=0.01)


# ---------------------------------------------------------------- time machine

def _history(sessions=25, seed=1):
    rng = np.random.default_rng(seed)
    frames, day = [], date(2026, 9, 1)
    while len(frames) < sessions:
        if calendar.is_trading_day(day) and not calendar.special_session(day):
            closes = 100 * np.cumprod(1 + rng.normal(0, 0.002, timemachine.SESSION_BARS))
            opens = np.concatenate([[100], closes[:-1]])
            rows = [(o, max(o, c) * 1.001, min(o, c) * 0.999, c, 1000) for o, c in zip(opens, closes)]
            frames.append(bars(day, rows))
        day += timedelta(days=1)
    return pd.concat(frames)


def test_time_machine_is_deterministic_and_probabilities_sum_to_one():
    frame = _history()
    kwargs = dict(entry=100.0, stop=99.0, target=102.0, entry_time=at(date(2026, 12, 1), 10, 0),
                  flat_by=time(15, 15), replays=2000)
    a = timemachine.run(frame, **kwargs)
    b = timemachine.run(frame, **kwargs)
    mc = a["monte_carlo"]
    assert mc == b["monte_carlo"]
    assert mc["p_target"] + mc["p_stop"] + mc["p_neither"] == pytest.approx(1.0, abs=1e-3)
    assert a["pool"]["sessions"] == 25 and len(mc["hist"]["bins"]) == timemachine.HIST_BINS
    assert a["verdict"]["label"] in {"COIN_FLIP", "LEANS_TARGET", "LEANS_STOP", "STRONG_TARGET", "STRONG_STOP",
                                     "UNDECIDED"}


def test_time_machine_needs_enough_history_and_valid_plan():
    with pytest.raises(timemachine.TimeMachineError, match="at least"):
        timemachine.run(_history(sessions=5), entry=100, stop=99, target=102,
                        entry_time=at(date(2026, 12, 1), 10, 0), flat_by=time(15, 15))
    with pytest.raises(timemachine.TimeMachineError, match="stop < entry < target"):
        timemachine.run(_history(), entry=100, stop=101, target=102,
                        entry_time=at(date(2026, 12, 1), 10, 0), flat_by=time(15, 15))


def test_simulate_counts_stop_first_when_both_hit_in_one_bar():
    pool = np.full((timemachine.SESSION_BARS, 1, 4), 1.0)
    pool[:, 0, 1] = 1.05      # every bar's high reaches the target
    pool[:, 0, 2] = 0.95      # ... and its low reaches the stop
    out = timemachine.simulate(pool, 100, 98, 104, k=10, last=60, replays=100, window=0)
    assert out["p_stop"] == 1.0 and out["p_target"] == 0.0


@pytest.mark.parametrize("p_t,p_s,r,label", [(0.5, 0.5, 1.0, "COIN_FLIP"), (0.6, 0.4, 1.0, "LEANS_TARGET"),
                                             (0.8, 0.2, 1.0, "STRONG_TARGET"), (0.3, 0.7, 1.0, "STRONG_STOP"),
                                             (0.34, 0.66, 2.0, "COIN_FLIP")])
def test_verdict_against_break_even(p_t, p_s, r, label):
    assert rules.verdict(p_t, p_s, 0.0, r)["label"] == label


def test_verdict_notes_many_undecided():
    v = rules.verdict(0.2, 0.2, 0.6, 1.0)
    assert v["notes"] and "neither" in v["notes"][0]


# ---------------------------------------------------------------- journal

def test_journal_stats():
    trades = [
        {"closed_at": "2026-11-03T05:00:00Z", "realized_pnl_inr": 2000, "r_multiple": 2.0, "setup": "orb",
         "stop_rule": "or_mid", "exit_reason": "TARGET", "entry_hour": 10, "symbol": "A"},
        {"closed_at": "2026-11-04T05:00:00Z", "realized_pnl_inr": -1000, "r_multiple": -1.0, "setup": "orb",
         "stop_rule": "or_mid", "exit_reason": "STOP", "entry_hour": 10, "symbol": "B"},
        {"closed_at": "2026-11-05T05:00:00Z", "realized_pnl_inr": -500, "r_multiple": -0.5, "setup": "level",
         "stop_rule": "pct", "exit_reason": "FLAT_BY", "entry_hour": 13, "symbol": "C"},
    ]
    out = journal.journal_stats(trades)
    o = out["overall"]
    assert o["trades"] == 3 and o["wins"] == 1 and o["total_pnl_inr"] == 500
    assert o["profit_factor"] == pytest.approx(2000 / 1500, abs=0.01)
    assert o["max_drawdown_inr"] == -1500
    assert [p["equity"] for p in out["equity_curve"]] == [2000, 1000, 500]
    assert {b["key"] for b in out["by_setup"]} == {"orb", "level"}
    assert journal.trade_r(100, 98, 104) == 2.0 and journal.trade_r(100, 100, 101) is None


def test_time_machine_tolerates_yahoo_gaps():
    """Yahoo drops the post-flat-by bars and the odd quiet bar; those sessions must still count."""
    frame = _history()
    trimmed = []
    for i, (day, group) in enumerate(frame.groupby(frame.index.date)):
        group = group.iloc[:-3]                                  # 15:15-15:25 missing (after flat-by)
        if i % 3 == 0:
            group = group.drop(group.index[30])                  # one interior gap, filled flat
        trimmed.append(group)
    gappy = pd.concat(trimmed)
    sessions, short = timemachine.split_full_sessions(gappy, date(2026, 12, 1), last_slot=timemachine.until_slot(time(15, 15)))
    assert len(sessions) == 25 and not short
    filled = sessions[0][1]
    assert filled[30, 0] == filled[30, 3] == filled[29, 3]       # flat bar at the previous close
    out = timemachine.run(gappy, entry=100.0, stop=99.0, target=102.0, entry_time=at(date(2026, 12, 1), 10, 0),
                          flat_by=time(15, 15), replays=500)
    assert out["pool"]["sessions"] == 25

    too_gappy = pd.concat([g.drop(g.index[10:16]) for _, g in frame.groupby(frame.index.date)])
    sessions, short = timemachine.split_full_sessions(too_gappy, date(2026, 12, 1), last_slot=71)
    assert not sessions and short[0]["missing"] == 6


# ---------------------------------------------------------------- calendar sync and status

def test_calendar_year_status_and_nse_sync_overlay(tmp_path, monkeypatch):
    from app.market import calendar_sync
    monkeypatch.setattr(calendar, "SYNC_FILE", tmp_path / "synced.json")
    calendar.reload()
    try:
        assert calendar.year_status(date(2026, 6, 1)) == "official"
        assert calendar.year_status(date(2027, 6, 1)) == "tentative"
        assert not calendar.is_year_verified(date(2027, 6, 1))
        assert calendar.year_status(date(2031, 6, 1)) == "missing"
        assert calendar.holiday_name(date(2027, 1, 26)) == "Republic Day"

        payload = {"CM": [{"tradingDate": "26-Jan-2027", "description": "Republic Day"},
                          {"tradingDate": "05-Feb-2027", "description": "Some Holiday*"},
                          {"tradingDate": "garbage"}],
                   "FO": [{"tradingDate": "08-Feb-2027", "description": "F&O only"}]}
        years = calendar_sync.parse_holidays(payload)
        assert years == {"2027": {"2027-01-26": "Republic Day", "2027-02-05": "Some Holiday"}}
        calendar_sync.write_synced(years)

        assert calendar.year_status(date(2027, 6, 1)) == "official"
        assert calendar.holiday_name(date(2027, 2, 5)) == "Some Holiday"
        assert calendar.holiday_name(date(2027, 3, 22)) is None           # tentative Holi replaced
        assert calendar.special_session(date(2027, 10, 29))               # bundled Muhurat kept
        assert calendar.market_status(at(date(2027, 2, 5), 11, 0))["calendar_status"] == "official"
    finally:
        monkeypatch.undo()
        calendar.reload()


# ---------------------------------------------------------------- ORB scan gap filling

def test_orb_scan_fills_small_gaps_but_not_stale_or_broken_charts():
    from app.domains.trading.scanner import _fill_gaps
    day = TRADING_DAY
    now = at(day, 10, 15)                                   # bars 0..11 complete
    rows = [(100, 101, 99.5, 100.5, 1000)] * 12
    full = bars(day, rows)
    assert _fill_gaps(full, now) is full

    gappy = full.drop(full.index[[5, 8]])
    filled = _fill_gaps(gappy, now)
    assert filled is not None and len(filled) == 12 and filled.attrs["gaps_filled"] == 2
    flat = filled.iloc[5]
    assert flat.Open == flat.High == flat.Low == flat.Close == full.iloc[4].Close and flat.Volume == 0

    assert _fill_gaps(full.drop(full.index[[1]]), now) is None          # opening range must be real
    assert _fill_gaps(full.iloc[:-1], now) is None                      # latest bar missing = stale
    assert _fill_gaps(full.drop(full.index[[4, 5, 6, 7]]), now) is None  # too many gaps

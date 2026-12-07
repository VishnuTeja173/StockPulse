"""Time Machine: rehearse a plan before taking it (NSE adaptation of trader-timemachine).

Monte Carlo
    The pool is full sessions only (every 5-minute bar from 09:15 to 15:30 = 75 bars) from
    the last ~60 days, strictly before the plan's day. Each bar is stored as O/H/L/C divided
    by the previous bar's close. A replay walks from the bar after the entry to the flat-by
    bar, drawing for each step a past bar from the same time of day (±2 bars) and scaling it
    to the running price. A bar that touches both the stop and the target counts as the stop.
    10,000 replays with a fixed seed (19) so results repeat.

History
    The same rule on every past full session: first completed close above the opening range,
    stop rule, R target, stop checked first, else exit at the flat-by bar's close.
"""
import statistics
from datetime import date, datetime, time
from typing import Any, Dict, List, Optional

import numpy as np
import pandas as pd

from app.domains.trading import rules

SESSION_BARS = 75          # 09:15-15:30 in 5-minute bars
BAR_MINUTES = 5
OPEN_MINUTE = 9 * 60 + 15
MIN_SESSIONS = 20
BAND_Q = (0.05, 0.25, 0.5, 0.75, 0.95)
HIST_BINS = 24
SAMPLE_PATHS = 40


class TimeMachineError(ValueError):
    pass


def slot_of(t: time) -> int:
    return (t.hour * 60 + t.minute - OPEN_MINUTE) // BAR_MINUTES


def until_slot(flat_by: time) -> int:
    """The last bar to simulate: the bar that *ends* at flat-by."""
    return max(1, min(SESSION_BARS - 1, (flat_by.hour * 60 + flat_by.minute - OPEN_MINUTE) // BAR_MINUTES - 1))


MAX_GAP_BARS = 3           # Yahoo drops a few zero-volume NSE bars; fill at most this many per session


def split_full_sessions(frame: pd.DataFrame, before: date, last_slot: int = SESSION_BARS - 1):
    """[(date, ndarray[last_slot + 1, 4] of O/H/L/C)] for sessions strictly before `before` that are
    complete from the open through `last_slot` (the flat-by bar), plus the sessions left out.

    Yahoo routinely omits a few bars (most often the last ones after 15:15, sometimes a quiet
    bar mid-session). Bars after `last_slot` are never simulated, so they are not required; up to
    MAX_GAP_BARS interior gaps are filled with a flat bar at the previous close."""
    full, short = [], []
    n = last_slot + 1
    for day, group in frame.groupby(frame.index.date):
        if day >= before:
            continue
        slots = np.array([slot_of(t) for t in group.index.time])
        keep = (slots >= 0) & (slots < n)
        values = group[["Open", "High", "Low", "Close"]].to_numpy(dtype=float)[keep]
        slots = slots[keep]
        missing = n - len(set(slots.tolist()))
        if len(slots) == 0 or slots.min() != 0 or missing > MAX_GAP_BARS:
            short.append({"date": day.isoformat(), "bars": int(len(group)), "missing": int(missing)})
            continue
        bars = np.full((n, 4), np.nan)
        bars[slots] = values
        for i in range(1, n):
            if np.isnan(bars[i, 3]):
                bars[i] = bars[i - 1, 3]
        full.append((day, bars))
    return full, short


def build_pool(sessions) -> np.ndarray:
    """pool[slot, session, (o,h,l,c)] relative to the previous bar's close (slot 0 unused)."""
    data = np.stack([bars for _, bars in sessions])          # (S, N, 4)
    prev_close = data[:, :-1, 3:4]                            # (S, N-1, 1)
    rel = data[:, 1:, :] / prev_close                         # (S, N-1, 4)
    pool = np.full((data.shape[1], len(sessions), 4), np.nan)
    pool[1:] = np.transpose(rel, (1, 0, 2))
    return pool


def simulate(pool: np.ndarray, entry: float, stop: float, target: float, k: int, last: int,
             replays: int = 10000, seed: int = 19, window: int = 2) -> Dict[str, Any]:
    """Monte Carlo of bars k+1..last. Returns probabilities, R stats, fan bands and a histogram."""
    steps = last - k
    if steps < 1:
        raise TimeMachineError("No bars remain between the entry and flat-by to simulate.")
    risk = entry - stop
    r_target = round((target - entry) / risk, 4)
    rng = np.random.default_rng(seed)
    base = np.arange(k + 1, last + 1)
    offsets = rng.integers(-window, window + 1, size=(replays, steps)) if window else np.zeros((replays, steps), int)
    slots = np.clip(base[None, :] + offsets, 1, pool.shape[0] - 1)
    picks = rng.integers(0, pool.shape[1], size=(replays, steps))
    draws = pool[slots, picks]                                  # (R, steps, 4)
    closes_rel = draws[:, :, 3]
    path = entry * np.cumprod(closes_rel, axis=1)               # close after each step
    prev = np.concatenate([np.full((replays, 1), entry), path[:, :-1]], axis=1)
    hit_stop = prev * draws[:, :, 2] <= stop
    hit_target = prev * draws[:, :, 1] >= target
    any_hit = hit_stop | hit_target
    first = np.where(any_hit.any(axis=1), any_hit.argmax(axis=1), -1)
    rows = np.arange(replays)
    decided = first >= 0
    stop_first = np.zeros(replays, bool)
    stop_first[decided] = hit_stop[rows[decided], first[decided]]   # both in one bar -> stop
    target_first = decided & ~stop_first
    final = path[:, -1]
    r_values = np.where(stop_first, -1.0, np.where(target_first, r_target, (final - entry) / risk))
    green = target_first | (~decided & (final > entry))
    bands = np.quantile(np.concatenate([np.full((replays, 1), entry), path], axis=1), BAND_Q, axis=0).T
    lo, hi = np.quantile(final, [0.01, 0.99])
    counts, _ = np.histogram(final, bins=HIST_BINS, range=(lo, hi) if hi > lo else (lo - 1, hi + 1))
    return {
        "replays": replays, "seed": seed, "window": window, "bars_left": steps,
        "p_target": round(float(target_first.mean()), 4), "p_stop": round(float(stop_first.mean()), 4),
        "p_neither": round(float((~decided).mean()), 4), "p_green": round(float(green.mean()), 4),
        "median_close": round(float(np.median(final)), 2), "p5_close": round(float(np.quantile(final, 0.05)), 2),
        "p95_close": round(float(np.quantile(final, 0.95)), 2), "avg_R": round(float(r_values.mean()), 3),
        "r_at_target": r_target,
        "bands": [[round(float(v), 2) for v in row] for row in bands],
        "band_quantiles": list(BAND_Q),
        "sample_paths": [[round(entry, 2)] + [round(float(v), 2) for v in p] for p in path[:SAMPLE_PATHS]],
        "hist": {"lo": round(float(lo), 2), "hi": round(float(hi), 2), "bins": [int(c) for c in counts]},
    }


def history_replay(sessions, range_minutes: int, stop_rule: str, target_r: float, last: int,
                   stop_pct: float = 1.0, atr_k: float = 1.0) -> Dict[str, Any]:
    """The plan's ORB rule on every past full session."""
    n = range_minutes // BAR_MINUTES
    trades: List[dict] = []
    for day, bars in sessions:
        oh, ol = float(bars[:n, 1].max()), float(bars[:n, 2].min())
        kk = next((i for i in range(n, last + 1) if bars[i, 3] > oh), None)
        if kk is None:
            continue
        atr = None
        if stop_rule == "atr":
            atr, _ = rules.atr_of_bars(bars[:kk + 1, 1], bars[:kk + 1, 2], bars[:kk + 1, 3])
        try:
            plan = rules.compute_plan(float(bars[kk, 3]), stop_rule, or_high=oh, or_low=ol, stop_pct=stop_pct,
                                      atr=atr, atr_k=atr_k, target_r=target_r)
        except rules.PlanError:
            continue
        e, s, t = plan["entry"], plan["stop"], plan["target"]
        risk = e - s
        outcome = None
        for b in bars[kk + 1:last + 1]:
            if b[2] <= s:
                outcome = "stop"
                break
            if b[1] >= t:
                outcome = "target"
                break
        close = float(bars[last, 3])
        r = (t - e) / risk if outcome == "target" else -1.0 if outcome == "stop" else (close - e) / risk
        minute = OPEN_MINUTE + BAR_MINUTES * (kk + 1)
        trades.append({"date": day.isoformat(), "time": f"{minute // 60:02d}:{minute % 60:02d}", "entry": e,
                       "stop": s, "target": t, "outcome": outcome or "flat_by", "R": round(r, 2)})
    decided = [x for x in trades if x["outcome"] in ("target", "stop")]
    return {
        "sessions": len(sessions), "triggered": len(trades),
        "target": sum(x["outcome"] == "target" for x in trades),
        "stop": sum(x["outcome"] == "stop" for x in trades),
        "flat_by": sum(x["outcome"] == "flat_by" for x in trades),
        "green": sum(x["R"] > 0 for x in trades),
        "win_rate": round(sum(x["outcome"] == "target" for x in decided) / len(decided), 4) if decided else None,
        "avg_R": round(statistics.mean(x["R"] for x in trades), 3) if trades else None,
        "trades": trades[-30:],
    }


def run(frame: pd.DataFrame, *, entry: float, stop: float, target: float, entry_time: datetime,
        flat_by: time, range_minutes: int = 15, stop_rule: str = "or_mid", target_r: float = 2.0,
        stop_pct: float = 1.0, atr_k: float = 1.0, replays: int = 10000, seed: int = 19,
        window: int = 2) -> Dict[str, Any]:
    """Monte Carlo + history + verdict for one plan, from 5-minute bars."""
    if not stop < entry < target:
        raise TimeMachineError("The plan needs stop < entry < target (long only).")
    last = until_slot(flat_by)
    sessions, short = split_full_sessions(frame, entry_time.date(), last_slot=last)
    if len(sessions) < MIN_SESSIONS:
        raise TimeMachineError(f"Only {len(sessions)} full past sessions are available; at least "
                               f"{MIN_SESSIONS} are needed for a fair replay.")
    k = slot_of(entry_time.time())
    if k >= last:
        raise TimeMachineError("The entry is at or after the flat-by bar; nothing is left to simulate.")
    if k < 0:
        raise TimeMachineError("The entry time is before the session opens.")
    mc = simulate(build_pool(sessions), entry, stop, target, k, last, replays=replays, seed=seed, window=window)
    history = history_replay(sessions, range_minutes, stop_rule, target_r, last, stop_pct=stop_pct, atr_k=atr_k)
    verdict = rules.verdict(mc["p_target"], mc["p_stop"], mc["p_neither"], mc["r_at_target"], mc["avg_R"])
    first_minute = OPEN_MINUTE + BAR_MINUTES * (k + 1)
    return {
        "plan": {"entry": entry, "stop": stop, "target": target, "entry_bar": k,
                 "entry_time": f"{first_minute // 60:02d}:{(first_minute % 60):02d}",
                 "flat_by": flat_by.strftime("%H:%M"), "last_bar": last},
        "pool": {"sessions": len(sessions), "first": sessions[0][0].isoformat(), "last": sessions[-1][0].isoformat(),
                 "skipped_short_sessions": short},
        "monte_carlo": mc, "history": history, "verdict": verdict,
        "disclaimer": "Replays of past price behaviour, not a forecast. Fees, slippage and gaps are not modelled.",
    }


def verdict_snapshot(result: Dict[str, Any], computed_at: Optional[datetime] = None) -> Dict[str, Any]:
    """The compact copy stored on a paper trade."""
    mc, v = result["monte_carlo"], result["verdict"]
    return {"label": v["label"], "headline": v["headline"], "p_target": mc["p_target"], "p_stop": mc["p_stop"],
            "p_neither": mc["p_neither"], "avg_R": mc["avg_R"], "break_even": v["break_even"],
            "history_win_rate": result["history"]["win_rate"], "sessions": result["pool"]["sessions"],
            "computed_at": (computed_at or datetime.now()).isoformat(timespec="seconds")}

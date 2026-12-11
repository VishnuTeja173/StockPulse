"""Test a candidate rule change on the agent's 60-day replay before adopting it.

    python scripts/agent_experiment.py

Runs the live desk (with lessons) unchanged, then with each variant of the rule plan, on the same bars,
and prints the results for the whole period and for each half. A change is only worth adopting when it
helps in both halves; one good half is usually noise.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from agent_backtest import replay_day  # noqa: E402

from app.domains.agent import engine, lessons  # noqa: E402
from app.domains.trading import scanner  # noqa: E402
from app.market import calendar, data_provider, universe  # noqa: E402

BASE_RULES = engine._rules_ideas


def _replan(idea, stop):
    risk = idea.entry - stop
    return idea.model_copy(update={"stop": round(stop, 2), "target1": round(idea.entry + 1.5 * risk, 2),
                                   "target2": round(idea.entry + 2.5 * risk, 2)})


def stop_floor(pct):
    """Widen any stop tighter than `pct`% to `pct`% (targets keep their R multiples)."""
    def rules(candidates, dossiers, now):
        out = []
        for idea in BASE_RULES(candidates, dossiers, now):
            if (idea.entry - idea.stop) / idea.entry * 100 < pct:
                idea = _replan(idea, idea.entry * (1 - pct / 100))
            out.append(idea)
        return out
    return rules


def confirm_above_bar():
    """Do not buy at market: wait for a 5-minute close above the signal bar's high."""
    def rules(candidates, dossiers, now):
        out = []
        for idea in BASE_RULES(candidates, dossiers, now):
            bar_high = dossiers[idea.symbol]["intraday"]["last_8_candles_5m"][-1]["h"]
            entry = round(max(idea.entry, bar_high) * 1.0005, 2)
            moved = idea.model_copy(update={"entry_type": "BREAKOUT", "entry": entry})
            out.append(_replan(moved, idea.stop))
        return out
    return rules


VARIANTS = {"baseline (live)": BASE_RULES, "stop at least 0.5%": stop_floor(0.5),
            "stop at least 0.7%": stop_floor(0.7), "wait for a close above the signal bar": confirm_above_bar()}


def main():
    symbols = scanner._universe(universe.DEFAULT_INDEX, 200)
    frames = {s: f for s, f in data_provider.batch_intraday(symbols, period="60d", interval="5m").items() if not f.empty}
    nifty = data_provider.index_intraday("^NSEI", "60d", "5m")
    days = sorted({d for d in nifty.index.date if calendar.is_trading_day(d)})
    half = days[len(days) // 2]
    statuses = lessons.default_statuses()
    for name, rules in VARIANTS.items():
        engine._rules_ideas = rules
        rows = []
        for day in days:
            real, _, _ = replay_day(day, frames, nifty, statuses)
            rows += [(day, i["obj"].result_r) for i in real if i["obj"].result_r is not None]
        line = [f"{name:40s}"]
        for label, sel in (("all", rows), ("1st half", [r for r in rows if r[0] < half]),
                           ("2nd half", [r for r in rows if r[0] >= half])):
            rs = [r for _, r in sel]
            if rs:
                line.append(f"{label}: n={len(rs):3d} win={sum(r > 0 for r in rs) / len(rs) * 100:4.1f}% "
                            f"avg={sum(rs) / len(rs):+.3f}R tot={sum(rs):+6.1f}R")
        print(" | ".join(line), flush=True)
    engine._rules_ideas = BASE_RULES


if __name__ == "__main__":
    main()

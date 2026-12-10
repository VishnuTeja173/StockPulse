"""Replay the intraday agent's rule-based desk over recent sessions on real NSE 5-minute bars.

    python scripts/agent_backtest.py                 # with the lessons (the live behaviour)
    python scripts/agent_backtest.py --no-lessons    # the desk before it learned anything
    python scripts/agent_backtest.py --day 2026-12-10 --verbose

Uses the agent's own code (scanner, dossier, rule plan, level checks, lessons, idea state machine) with
only bars completed at each review time, every AGENT_REVIEW_MINUTES from 09:30 to 14:45. News and
the daily block are skipped (the rule plan does not use them). Yahoo keeps about 60 days of 5m bars.
Results assume the plan is followed exactly; fees and slippage are not included.
"""
import argparse
import json
import sys
from datetime import date, datetime, time, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pandas as pd  # noqa: E402

import models  # noqa: E402
from app.domains.agent import dossier as dossier_mod  # noqa: E402
from app.domains.agent import engine, lessons  # noqa: E402
from app.domains.trading import scanner  # noqa: E402
from app.market import calendar, data_provider, universe  # noqa: E402


def _at(day: date, hh: int, mm: int) -> datetime:
    return calendar.as_ist(datetime.combine(day, time(hh, mm)))


def replay_day(day, frames, nifty, statuses, use_lessons=True, step=15):
    dossier_mod.news_block = lambda symbol, name: []
    dossier_mod.daily_block = lambda symbol, session_date: {}
    frames = {s: f[f.index.date <= day] for s, f in frames.items()}
    frames = {s: f for s, f in frames.items() if len(f) and f.index[-1].date() == day}
    real, shadow, aside_reviews = [], [], 0
    t = _at(day, 9, 30)
    while t.time() <= engine.LAST_ENTRY:
        open_real = [i for i in real if i["obj"].status in engine.OPEN_STATES]
        losses = sum(1 for i in real if (i["obj"].result_r or 0) < 0)
        stopped = use_lessons and losses >= lessons.MAX_LOSSES_PER_DAY
        if not stopped and len(open_real) < engine.MAX_OPEN_IDEAS and len(real) < engine.MAX_IDEAS_PER_DAY:
            market = lessons.market_context(t, nifty)
            aside = []
            if use_lessons:
                aside = lessons.violations({"market_above_vwap": market["above_vwap"] if market else None,
                                            "market_slope_30m_pct": market["slope_30m_pct"] if market else None,
                                            "time": t.strftime("%H:%M")},
                                           statuses, market_only=True)
                aside_reviews += bool(aside)
            rows = []
            for s, f in frames.items():
                try:
                    rows.append(scanner._live_candidate(s, f, t))
                except ValueError:
                    pass
            order = {"STRONG": 0, "WATCH": 1, "WAIT": 2, "WEAK": 3}
            rows.sort(key=lambda r: (order.get(r["signal"], 9), -r["score"], -r["change_percent"]))
            seen = {i["obj"].symbol for i in real + shadow}
            picks = [r for r in rows[:25] if r["symbol"] not in seen and
                     (r["signal"] == "STRONG" or (r["signal"] == "WATCH" and r["score"] >= 55))][:engine.MAX_CANDIDATES]
            dossiers = {}
            for r in picks:
                try:
                    dossiers[r["symbol"]] = dossier_mod.build(r["symbol"], t, scan_row=r, frame=frames[r["symbol"]])
                except Exception:  # noqa: BLE001
                    pass
            slots = min(engine.MAX_OPEN_IDEAS - len(open_real), engine.MAX_IDEAS_PER_DAY - len(real))
            if use_lessons:
                slots = min(slots, lessons.MAX_NEW_PER_REVIEW)
            send, held, _, _ = engine.screen(engine._rules_ideas(picks, dossiers, t), dossiers, market, t,
                                             statuses if use_lessons else {}, slots, standing_aside=bool(aside))
            for bucket, items in ((real, send), (shadow, held)):
                for raw, clean, ctx, broken in items:
                    obj = models.TradeIdea(symbol=raw.symbol, entry_type=raw.entry_type, status="ACTIVE", updates=[],
                                           **clean)
                    bucket.append({"obj": obj, "ctx": ctx, "broken": [b["key"] for b in broken] or ["market"],
                                   "last_bar": dossiers[raw.symbol]["intraday"]["last_bar_iso"], "time": t})
        nxt = t + timedelta(minutes=step)
        end = nxt if nxt.time() <= engine.LAST_ENTRY else _at(day, 15, 30)
        for item in real + shadow:
            o = item["obj"]
            if o.status not in engine.OPEN_STATES:
                continue
            f = frames[o.symbol]
            bars = f[(f.index.date == day) & (f.index > datetime.fromisoformat(item["last_bar"]))
                     & (f.index + pd.Timedelta(minutes=5) <= end)]
            if not bars.empty:
                engine.track_idea(o, bars, end)
                item["last_bar"] = bars.index[-1].isoformat()
        t = nxt
    for item in real + shadow:
        o = item["obj"]
        if o.status in engine.OPEN_STATES:
            f = frames[o.symbol]
            engine.track_idea(o, f[(f.index.date == day) & (f.index > datetime.fromisoformat(item["last_bar"]))],
                              _at(day, 15, 30))
    return real, shadow, aside_reviews


def _summary(items):
    rs = [i["obj"].result_r for i in items if i["obj"].result_r is not None]
    if not rs:
        return {"trades": 0}
    return {"trades": len(rs), "win_rate": round(sum(r > 0 for r in rs) / len(rs) * 100, 1),
            "avg_r": round(sum(rs) / len(rs), 3), "total_r": round(sum(rs), 2)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-lessons", action="store_true")
    ap.add_argument("--day", help="replay one day (YYYY-MM-DD)")
    ap.add_argument("--verbose", action="store_true")
    ap.add_argument("--json", help="write per-trade results here")
    args = ap.parse_args()
    symbols = scanner._universe(universe.DEFAULT_INDEX, 200)
    frames = {s: f for s, f in data_provider.batch_intraday(symbols, period="60d", interval="5m").items() if not f.empty}
    nifty = data_provider.index_intraday("^NSEI", "60d", "5m")
    days = sorted({d for d in nifty.index.date if calendar.is_trading_day(d)})
    if args.day:
        days = [date.fromisoformat(args.day)]
    statuses = lessons.default_statuses()
    all_real, all_shadow, per_day, rows = [], [], [], []
    for day in days:
        real, shadow, aside = replay_day(day, frames, nifty, statuses, use_lessons=not args.no_lessons)
        all_real += real
        all_shadow += shadow
        day_r = round(sum(i["obj"].result_r or 0 for i in real), 2)
        per_day.append(day_r)
        print(f"{day}  sent {len(real)}  net {day_r:+.2f}R  held back {len(shadow)} "
              f"({sum(i['obj'].result_r or 0 for i in shadow):+.2f}R)  reviews standing aside {aside}")
        for item, kind in [(i, "SENT") for i in real] + [(i, "HELD") for i in shadow]:
            o = item["obj"]
            rows.append({"day": str(day), "kind": kind, "symbol": o.symbol, "time": item["time"].strftime("%H:%M"),
                         "entry": o.entry, "stop": o.stop, "target1": o.target1, "status": o.status,
                         "r": o.result_r, "broken": item["broken"] if kind == "HELD" else []})
            if args.verbose:
                print(f"   {kind} {o.symbol:12s} {item['time']:%H:%M} entry {o.entry} stop {o.stop} "
                      f"t1 {o.target1} -> {o.status} {o.result_r}R {item['broken'] if kind == 'HELD' else ''}")
    out = {"days": len(days), "sent": _summary(all_real), "held_back": _summary(all_shadow),
           "losing_days": sum(1 for r in per_day if r < 0), "worst_day_r": min(per_day) if per_day else None,
           "best_day_r": max(per_day) if per_day else None,
           "lessons": {k: v for k, v in statuses.items()} if not args.no_lessons else "off"}
    print(json.dumps(out, indent=1))
    if args.json:
        Path(args.json).write_text(json.dumps(rows, indent=0))


if __name__ == "__main__":
    main()

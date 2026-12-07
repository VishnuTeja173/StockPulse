"""Journal analytics over closed paper trades (pure)."""
import statistics
from collections import defaultdict
from typing import Any, Dict, Iterable, List, Optional


def trade_r(entry: float, stop: float, exit_price: Optional[float]) -> Optional[float]:
    risk = entry - stop
    if exit_price is None or risk <= 0:
        return None
    return round((exit_price - entry) / risk, 3)


def _group_stats(trades: List[dict]) -> Dict[str, Any]:
    rs = [t["r_multiple"] for t in trades if t.get("r_multiple") is not None]
    pnl = [t.get("realized_pnl_inr") or 0.0 for t in trades]
    wins = [p for p in pnl if p > 0]
    losses = [p for p in pnl if p < 0]
    return {
        "trades": len(trades),
        "wins": len(wins), "losses": len(losses),
        "win_rate": round(len(wins) / len(trades), 4) if trades else None,
        "avg_R": round(statistics.mean(rs), 3) if rs else None,
        "total_pnl_inr": round(sum(pnl), 2),
        "avg_win_inr": round(statistics.mean(wins), 2) if wins else None,
        "avg_loss_inr": round(statistics.mean(losses), 2) if losses else None,
        "profit_factor": round(sum(wins) / abs(sum(losses)), 2) if losses else (None if not wins else float("inf")),
    }


def journal_stats(closed: Iterable[dict]) -> Dict[str, Any]:
    """Win rate, expectancy, profit factor, drawdown, equity curve and breakdowns.

    Each trade dict needs: closed_at (ISO), realized_pnl_inr, r_multiple, setup, stop_rule,
    exit_reason, entry_hour (IST hour of entry, may be None).
    """
    trades = sorted(closed, key=lambda t: t.get("closed_at") or "")
    overall = _group_stats(trades)
    rs = [t["r_multiple"] for t in trades if t.get("r_multiple") is not None]
    win_rate = overall["win_rate"] or 0.0
    avg_win_r = statistics.mean([r for r in rs if r > 0]) if any(r > 0 for r in rs) else 0.0
    avg_loss_r = statistics.mean([r for r in rs if r <= 0]) if any(r <= 0 for r in rs) else 0.0
    overall["expectancy_R"] = round(win_rate * avg_win_r + (1 - win_rate) * avg_loss_r, 3) if rs else None
    equity, peak, max_dd, curve = 0.0, 0.0, 0.0, []
    for t in trades:
        equity += t.get("realized_pnl_inr") or 0.0
        peak = max(peak, equity)
        max_dd = min(max_dd, equity - peak)
        curve.append({"time": t.get("closed_at"), "equity": round(equity, 2), "symbol": t.get("symbol")})
    overall["max_drawdown_inr"] = round(max_dd, 2)
    if overall.get("profit_factor") == float("inf"):
        overall["profit_factor"] = None

    def breakdown(key: str) -> List[dict]:
        groups: Dict[Any, List[dict]] = defaultdict(list)
        for t in trades:
            groups[t.get(key) if t.get(key) is not None else "unknown"].append(t)
        out = []
        for name, items in sorted(groups.items(), key=lambda kv: str(kv[0])):
            stats = _group_stats(items)
            if stats.get("profit_factor") == float("inf"):
                stats["profit_factor"] = None
            out.append({"key": name, **stats})
        return out

    return {"overall": overall, "equity_curve": curve, "by_setup": breakdown("setup"),
            "by_stop_rule": breakdown("stop_rule"), "by_exit_reason": breakdown("exit_reason"),
            "by_hour": breakdown("entry_hour")}

"""Rebuild the MA20/50/200 convergence history used by the screener's confidence and exit rule.

    python scripts/build_ma_events.py            # all NSE symbols in the universe, 6 years of daily closes
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.domains.screener import convergence  # noqa: E402
from app.market import universe  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--period", default="6y")
    args = ap.parse_args()
    frame = convergence.build_events(universe.all_symbols(), period=args.period)
    path = convergence.save(frame)
    known = frame.dropna(subset=["ret60f"])
    print(f"{len(frame)} events ({len(known)} with a 3-month outcome) {frame.date.min()}..{frame.date.max()} -> {path}")
    print(convergence.study()["by_score"])


if __name__ == "__main__":
    main()

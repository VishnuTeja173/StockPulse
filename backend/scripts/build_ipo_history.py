"""Build or extend data/ipo_history/nse_ipo_outcomes.csv from NSE + listing-day prices.

    python scripts/build_ipo_history.py              # last 3 years, only issues not in the file yet
    python scripts/build_ipo_history.py --years 5    # go further back
"""
import argparse
import logging
import sys
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.domains.ipo import history  # noqa: E402

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--years", type=float, default=3)
    parser.add_argument("--limit", type=int, default=None)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    start = date.today() - timedelta(days=int(args.years * 365))
    print(history.update(start=start, limit=args.limit))
    print(history.summarize())

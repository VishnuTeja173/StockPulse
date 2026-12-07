"""Refresh data/indexes.json and data/symbols.json from niftyindices.com constituent CSVs.

Run from backend/:  python -m scripts.fetch_indexes
SSL certificates are verified. Existing files are kept for any index that fails to download.
"""
import csv
import json
import urllib.request
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parents[1] / "data"
BASE = "https://niftyindices.com/IndexConstituent/"
NSE_URLS = {
    "NIFTY 50": "ind_nifty50list.csv",
    "NIFTY NEXT 50": "ind_niftynext50list.csv",
    "NIFTY 100": "ind_nifty100list.csv",
    "NIFTY 200": "ind_nifty200list.csv",
    "NIFTY 500": "ind_nifty500list.csv",
    "NIFTY MIDCAP 50": "ind_niftymidcap50list.csv",
    "NIFTY MIDCAP 100": "ind_niftymidcap100list.csv",
    "NIFTY MIDCAP 150": "ind_niftymidcap150list.csv",
    "NIFTY SMALLCAP 50": "ind_niftysmallcap50list.csv",
    "NIFTY SMALLCAP 100": "ind_niftysmallcap100list.csv",
    "NIFTY SMALLCAP 250": "ind_niftysmallcap250list.csv",
    "NIFTY BANK": "ind_niftybanklist.csv",
    "NIFTY AUTO": "ind_niftyautolist.csv",
    "NIFTY IT": "ind_niftyitlist.csv",
    "NIFTY PHARMA": "ind_niftypharmalist.csv",
    "NIFTY FMCG": "ind_niftyfmcglist.csv",
    "NIFTY METAL": "ind_niftymetallist.csv",
    "NIFTY REALTY": "ind_niftyrealtylist.csv",
    "NIFTY MEDIA": "ind_niftymedialist.csv",
    "NIFTY ENERGY": "ind_niftyenergylist.csv",
    "NIFTY INFRA": "ind_niftyinfralist.csv",
    "NIFTY FIN SERVICE": "ind_niftyfinlist.csv",
}


def fetch_rows(url: str):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (StockPulse index refresh)"})
    with urllib.request.urlopen(req, timeout=20) as response:
        lines = response.read().decode("utf-8", errors="replace").splitlines()
    rows = []
    for row in csv.DictReader(lines):
        # Malformed rows put extra cells in a list under the None key; ignore them.
        cleaned = {k.strip(): (v or "").strip() for k, v in row.items() if isinstance(k, str) and not isinstance(v, list)}
        symbol = cleaned.get("Symbol")
        if symbol and not symbol.upper().startswith("DUMMY"):
            rows.append(cleaned)
    return rows


def main() -> None:
    index_path = DATA_DIR / "indexes.json"
    symbols_path = DATA_DIR / "symbols.json"
    indexes = json.loads(index_path.read_text(encoding="utf-8")).get("indexes", {}) if index_path.exists() else {}
    names = {s["symbol"]: s for s in json.loads(symbols_path.read_text(encoding="utf-8"))} if symbols_path.exists() else {}
    for index_name, file_name in NSE_URLS.items():
        try:
            rows = fetch_rows(BASE + file_name)
        except Exception as exc:  # keep the previous list for this index
            print(f"! {index_name}: {exc}")
            continue
        if not rows:
            print(f"! {index_name}: no usable rows; keeping the previous list")
            continue
        indexes[index_name] = [r["Symbol"] + ".NS" for r in rows]
        for r in rows:
            names[r["Symbol"]] = {"symbol": r["Symbol"], "name": r.get("Company Name", r["Symbol"]),
                                  "industry": r.get("Industry", "")}
        print(f"  {index_name}: {len(rows)}")
    index_path.write_text(json.dumps({"indexes": indexes}, indent=2), encoding="utf-8")
    symbols_path.write_text(json.dumps(sorted(names.values(), key=lambda s: s["symbol"]), indent=1), encoding="utf-8")
    print(f"Wrote {len(indexes)} indexes and {len(names)} symbols.")


if __name__ == "__main__":
    main()

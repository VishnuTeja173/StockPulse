"""Re-apply verified SEBI RHP facts (data/ipo_curated/rhp_facts.json) to the IPO dataset CSVs.

Usage:  python scripts/apply_rhp_facts.py
"""
import json
import os
import sys

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from services.ipo_dataset_trainer import find_dataset_dir  # noqa: E402
from services.ipo_ingest.common import CURATED_DIR  # noqa: E402


def apply_rhp_facts() -> int:
    with open(os.path.join(CURATED_DIR, "rhp_facts.json"), encoding="utf-8") as fh:
        records = json.load(fh)["records"]

    data_dir = find_dataset_dir()
    master_path = os.path.join(data_dir, "master_ipo_2024_2025_2026.csv")
    facts_path = os.path.join(data_dir, "primary_facts_long_2024_2025_2026.csv")
    master_df = pd.read_csv(master_path)
    facts_df = pd.read_csv(facts_path).astype("object")
    for col in ("sector", "industry", "decision_outcome"):
        if col in master_df.columns:
            master_df[col] = master_df[col].astype("object")

    for record_id, data in records.items():
        idx = master_df[master_df["record_id"] == record_id].index
        if idx.empty:
            print(f"skip {record_id}: not in master CSV")
            continue
        for col, val in data["master"].items():
            if col not in master_df.columns:
                master_df[col] = None
            if master_df[col].dtype != "object" and isinstance(val, str):
                master_df[col] = master_df[col].astype("object")
            master_df.loc[idx, col] = val
        company = master_df.loc[idx[0], "company"]
        for field, (val, unit, period, src_url, src_page, conf) in data["facts"].items():
            f_idx = facts_df[(facts_df["record_id"] == record_id) & (facts_df["field"] == field)].index
            if f_idx.empty:
                continue
            facts_df.loc[f_idx, "value"] = str(val)
            facts_df.loc[f_idx, "unit"] = str(unit)
            facts_df.loc[f_idx, "period"] = str(period)
            facts_df.loc[f_idx, "source_url"] = str(src_url)
            facts_df.loc[f_idx, "source_page"] = str(src_page)
            facts_df.loc[f_idx, "evidence_text"] = (
                f"Verified restated RHP disclosure for {company}: {val} {unit} ({period})")
            facts_df.loc[f_idx, "confidence"] = conf
            facts_df.loc[f_idx, "status"] = "EXTRACTED_AND_VERIFIED"
        print(f"applied {record_id} ({company})")

    master_df.to_csv(master_path, index=False)
    facts_df.to_csv(facts_path, index=False)
    return len(records)


if __name__ == "__main__":
    print(f"Applied {apply_rhp_facts()} RHP records.")

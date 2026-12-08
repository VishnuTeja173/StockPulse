"""Undo the curated "upcoming" IPO list: real 2024 IPOs that carried invented 2026 dates.

The old hard-coded list (later data/ipo_curated/upcoming.json) gave Swiggy, Afcons, Sagility,
ACME Solar and NTPC Green listing dates in Oct 2026 plus made-up issue windows, GMP, lot size and
subscription figures, overwriting the dataset's correct values. It also added a duplicate NTPC Green
row and three SME issues known only from that list.

- Delete the rows that exist only because of the list (and everything hanging off them).
- Restore the dataset listing dates on the matched rows and clear the invented detail fields.

Revision ID: 0003
Revises: 0002
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0003"
down_revision: Union[str, None] = "0002"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# Rows created only by the list, matched by ticker and the invented listing date (older databases
# never recorded `source`).
CURATED_ONLY = {"NTPCGREEN": "2026-10-06", "TECO": "2026-10-03", "FORGEAUTO": "2026-10-01", "HVAX": "2026-09-30"}
# ticker -> listing date from data/ipo_dataset/master_ipo_2024_2025_2026.csv
DATASET_LISTING_DATES = {
    "AFCONS": "2024-11-04", "SWIGGY": "2024-11-13", "SAGILITY": "2024-11-12", "ACME": "2024-11-13",
}
CHILD_TABLES = (
    "ipo_details", "income_statements", "balance_sheets", "cash_flows", "shareholdings",
    "ipo_scores", "score_history", "ipo_sentiment_snapshots", "ipo_market_analyses",
)


def upgrade() -> None:
    bind = op.get_bind()
    ids = []
    for ticker, fake_date in CURATED_ONLY.items():
        ids += [r[0] for r in bind.execute(
            sa.text("SELECT id FROM ipo_companies WHERE ticker = :t AND (source = 'curated_upcoming' "
                    "OR CAST(listing_date AS VARCHAR(10)) = :d)"), {"t": ticker, "d": fake_date})]
    if ids:
        id_param = sa.bindparam("ids", expanding=True)
        for table in CHILD_TABLES:
            bind.execute(sa.text(f"DELETE FROM {table} WHERE company_id IN :ids").bindparams(id_param), {"ids": ids})
        bind.execute(sa.text("DELETE FROM ipo_companies WHERE id IN :ids").bindparams(id_param), {"ids": ids})

    for ticker, listed in DATASET_LISTING_DATES.items():
        row = bind.execute(sa.text("SELECT id FROM ipo_companies WHERE ticker = :t AND segment = 'Mainboard'"),
                           {"t": ticker}).first()
        if row is None:
            continue
        bind.execute(sa.text("UPDATE ipo_companies SET listing_date = :d WHERE id = :id"), {"d": listed, "id": row[0]})
        bind.execute(sa.text(
            "UPDATE ipo_details SET listing_date = :d, ipo_open_date = NULL, ipo_close_date = NULL, gmp = NULL, "
            "lot_size = NULL, subscription_total = NULL, listing_day_decision = NULL WHERE company_id = :id"),
            {"d": listed, "id": row[0]})


def downgrade() -> None:
    # Data-only correction: the invented values are not restored.
    pass

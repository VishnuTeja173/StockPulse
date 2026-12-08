"""Second pass of 0003, matching by company name.

0003 matched the dataset rows by ticker, which only works on databases created by the old code.
Databases built since the ticker generator was merged (production included) use generated tickers
such as SWIGGY / ACMESOLARH / AFCONSINFR, so match on the company name and the exact invented
listing date instead. Rows already corrected, or genuinely dated, are never touched.

Revision ID: 0004
Revises: 0003
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0004"
down_revision: Union[str, None] = "0003"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# (dataset name, curated name, invented listing date, real listing date from the dataset)
FIXES = (
    ("NTPC Green Energy", "NTPC Green Energy Ltd", "2026-10-06", "2024-11-27"),
    ("Afcons Infrastructure", "Afcons Infrastructure Ltd", "2026-10-04", "2024-11-04"),
    ("Swiggy", "Swiggy Ltd", "2026-10-10", "2024-11-13"),
    ("Sagility India", "Sagility India Ltd", "2026-10-05", "2024-11-12"),
    ("ACME Solar Holdings", "ACME Solar Holdings Ltd", "2026-10-08", "2024-11-13"),
)
# SME issues that exist only because of the curated list.
CURATED_ONLY = (
    ("TechEra Engineering Ltd", "2026-10-03"), ("Forge Auto International Ltd", "2026-10-01"),
    ("HVAX Technologies Ltd", "2026-09-30"),
)
CHILD_TABLES = (
    "ipo_details", "income_statements", "balance_sheets", "cash_flows", "shareholdings",
    "ipo_scores", "score_history", "ipo_sentiment_snapshots", "ipo_market_analyses",
)
DATE_IS = "CAST(listing_date AS VARCHAR(10)) = :d"


def upgrade() -> None:
    bind = op.get_bind()
    ids = []
    for name, fake in CURATED_ONLY:
        ids += [r[0] for r in bind.execute(sa.text(f"SELECT id FROM ipo_companies WHERE company_name = :n AND {DATE_IS}"),
                                           {"n": name, "d": fake})]
    if ids:
        id_param = sa.bindparam("ids", expanding=True)
        for table in CHILD_TABLES:
            bind.execute(sa.text(f"DELETE FROM {table} WHERE company_id IN :ids").bindparams(id_param), {"ids": ids})
        bind.execute(sa.text("DELETE FROM ipo_companies WHERE id IN :ids").bindparams(id_param), {"ids": ids})

    for dataset_name, curated_name, fake, real in FIXES:
        rows = [r[0] for r in bind.execute(
            sa.text(f"SELECT id FROM ipo_companies WHERE company_name IN (:a, :b) AND {DATE_IS}"),
            {"a": dataset_name, "b": curated_name, "d": fake})]
        for company_id in rows:
            bind.execute(sa.text("UPDATE ipo_companies SET listing_date = :d WHERE id = :id"), {"d": real, "id": company_id})
            bind.execute(sa.text(
                "UPDATE ipo_details SET listing_date = :d, ipo_open_date = NULL, ipo_close_date = NULL, gmp = NULL, "
                "lot_size = NULL, subscription_total = NULL, listing_day_decision = NULL WHERE company_id = :id"),
                {"d": real, "id": company_id})


def downgrade() -> None:
    pass

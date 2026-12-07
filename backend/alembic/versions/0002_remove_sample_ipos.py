"""Remove the fictional seed IPO companies (and everything that hangs off them).

They were demo fixtures loaded on every startup; they now live only in tests.

Revision ID: 0002
Revises: 0001
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0002"
down_revision: Union[str, None] = "0001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

SAMPLE_TICKERS = (
    "NEXATECH.NS", "CHEMCRAFT.NS", "DAILYFRESH.NS", "PAYQUICK.NS", "INFRABUILD.NS",
    "MEDIVISTA.NS", "VOLTRIDE.NS", "SWIFTCARGO.NS", "URBANNEST.NS", "CLOUDNINE.NS",
)
CHILD_TABLES = (
    "ipo_details", "income_statements", "balance_sheets", "cash_flows", "shareholdings",
    "ipo_scores", "score_history", "ipo_sentiment_snapshots", "ipo_market_analyses",
)


def upgrade() -> None:
    bind = op.get_bind()
    tickers = sa.bindparam("tickers", expanding=True)
    bind.execute(sa.text("UPDATE ipo_companies SET is_sample = :yes WHERE ticker IN :tickers")
                 .bindparams(tickers), {"yes": True, "tickers": list(SAMPLE_TICKERS)})
    ids = [r[0] for r in bind.execute(sa.text("SELECT id FROM ipo_companies WHERE is_sample = :yes"),
                                      {"yes": True})]
    if not ids:
        return
    id_param = sa.bindparam("ids", expanding=True)
    for table in CHILD_TABLES:
        bind.execute(sa.text(f"DELETE FROM {table} WHERE company_id IN :ids").bindparams(id_param),
                     {"ids": ids})
    bind.execute(sa.text("DELETE FROM ipo_companies WHERE id IN :ids").bindparams(id_param), {"ids": ids})


def downgrade() -> None:
    # Data-only migration: the sample companies are not restored (see tests/fixtures).
    pass

"""Trading agent: agent runs, trade ideas, IPO outlooks, and the per-user agent alert switch.

Revision ID: 0005
Revises: 0004
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0005"
down_revision: Union[str, None] = "0004"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    tables = set(sa.inspect(bind).get_table_names())
    if "agent_runs" not in tables:
        op.create_table(
            "agent_runs",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("kind", sa.String(), nullable=False),
            sa.Column("session_date", sa.String(), nullable=False),
            sa.Column("started_at", sa.DateTime(), nullable=False),
            sa.Column("finished_at", sa.DateTime(), nullable=True),
            sa.Column("status", sa.String(), nullable=False),
            sa.Column("source", sa.String(), nullable=False),
            sa.Column("model", sa.String(), nullable=True),
            sa.Column("input_tokens", sa.Integer(), nullable=False),
            sa.Column("output_tokens", sa.Integer(), nullable=False),
            sa.Column("cache_read_tokens", sa.Integer(), nullable=False),
            sa.Column("cost_usd", sa.Float(), nullable=False),
            sa.Column("candidates", sa.Integer(), nullable=False),
            sa.Column("ideas_created", sa.Integer(), nullable=False),
            sa.Column("summary", sa.Text(), nullable=False),
            sa.Column("payload", sa.JSON(), nullable=True),
        )
        op.create_index("ix_agent_runs_id", "agent_runs", ["id"])
        op.create_index("ix_agent_runs_kind", "agent_runs", ["kind"])
        op.create_index("ix_agent_runs_session_date", "agent_runs", ["session_date"])
    if "trade_ideas" not in tables:
        op.create_table(
            "trade_ideas",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("run_id", sa.Integer(), sa.ForeignKey("agent_runs.id", ondelete="SET NULL"), nullable=True),
            sa.Column("session_date", sa.String(), nullable=False),
            sa.Column("symbol", sa.String(), nullable=False),
            sa.Column("name", sa.String(), nullable=False),
            sa.Column("status", sa.String(), nullable=False),
            sa.Column("entry_type", sa.String(), nullable=False),
            sa.Column("setup", sa.String(), nullable=False),
            sa.Column("entry", sa.Float(), nullable=False),
            sa.Column("stop", sa.Float(), nullable=False),
            sa.Column("target1", sa.Float(), nullable=False),
            sa.Column("target2", sa.Float(), nullable=True),
            sa.Column("valid_until", sa.String(), nullable=False),
            sa.Column("confidence", sa.Integer(), nullable=False),
            sa.Column("reward_risk", sa.Float(), nullable=True),
            sa.Column("headline", sa.String(), nullable=False),
            sa.Column("rationale", sa.Text(), nullable=False),
            sa.Column("how_to_trade", sa.Text(), nullable=False),
            sa.Column("invalidation", sa.Text(), nullable=False),
            sa.Column("risks", sa.Text(), nullable=False),
            sa.Column("news_view", sa.Text(), nullable=False),
            sa.Column("source", sa.String(), nullable=False),
            sa.Column("model", sa.String(), nullable=True),
            sa.Column("evidence", sa.JSON(), nullable=True),
            sa.Column("updates", sa.JSON(), nullable=True),
            sa.Column("last_price", sa.Float(), nullable=True),
            sa.Column("high_since_entry", sa.Float(), nullable=True),
            sa.Column("low_since_entry", sa.Float(), nullable=True),
            sa.Column("triggered_at", sa.DateTime(), nullable=True),
            sa.Column("exit_price", sa.Float(), nullable=True),
            sa.Column("exit_at", sa.DateTime(), nullable=True),
            sa.Column("exit_reason", sa.String(), nullable=True),
            sa.Column("result_r", sa.Float(), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
        )
        for col in ("id", "session_date", "symbol", "status", "created_at"):
            op.create_index(f"ix_trade_ideas_{col}", "trade_ideas", [col])
    if "ipo_outlooks" not in tables:
        op.create_table(
            "ipo_outlooks",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("company_id", sa.Integer(), sa.ForeignKey("ipo_companies.id", ondelete="CASCADE"), nullable=False),
            sa.Column("company_name", sa.String(), nullable=False),
            sa.Column("as_of_date", sa.String(), nullable=False),
            sa.Column("stage", sa.String(), nullable=False),
            sa.Column("verdict", sa.String(), nullable=False),
            sa.Column("prob_listing_gain", sa.Float(), nullable=True),
            sa.Column("prob_gain_10", sa.Float(), nullable=True),
            sa.Column("median_gain_pct", sa.Float(), nullable=True),
            sa.Column("p25_gain_pct", sa.Float(), nullable=True),
            sa.Column("p75_gain_pct", sa.Float(), nullable=True),
            sa.Column("comparables_n", sa.Integer(), nullable=False),
            sa.Column("confidence", sa.Integer(), nullable=True),
            sa.Column("headline", sa.String(), nullable=False),
            sa.Column("summary", sa.Text(), nullable=False),
            sa.Column("plan", sa.Text(), nullable=False),
            sa.Column("risks", sa.Text(), nullable=False),
            sa.Column("source", sa.String(), nullable=False),
            sa.Column("details", sa.JSON(), nullable=True),
            sa.Column("actual_listing_gain_pct", sa.Float(), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
            sa.UniqueConstraint("company_id", "as_of_date", "stage", name="uq_ipo_outlook_day"),
        )
        for col in ("id", "company_id", "as_of_date"):
            op.create_index(f"ix_ipo_outlooks_{col}", "ipo_outlooks", [col])
    columns = {c["name"] for c in sa.inspect(bind).get_columns("trading_settings")}
    if "agent_alerts" not in columns:
        with op.batch_alter_table("trading_settings") as batch:
            batch.add_column(sa.Column("agent_alerts", sa.Boolean(), nullable=False, server_default="1"))


def downgrade() -> None:
    with op.batch_alter_table("trading_settings") as batch:
        batch.drop_column("agent_alerts")
    op.drop_table("ipo_outlooks")
    op.drop_table("trade_ideas")
    op.drop_table("agent_runs")

"""Practice account: virtual cash, orders, positions and daily snapshots.

Revision ID: 0007
Revises: 0006
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0007"
down_revision: Union[str, None] = "0006"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    tables = set(sa.inspect(op.get_bind()).get_table_names())
    if "practice_accounts" not in tables:
        op.create_table(
            "practice_accounts",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, unique=True),
            sa.Column("starting_cash", sa.Float(), nullable=False),
            sa.Column("cash", sa.Float(), nullable=False),
            sa.Column("reset_count", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("reset_at", sa.DateTime(), nullable=True),
        )
        op.create_index("ix_practice_accounts_id", "practice_accounts", ["id"])
        op.create_index("ix_practice_accounts_user_id", "practice_accounts", ["user_id"])
    if "practice_orders" not in tables:
        op.create_table(
            "practice_orders",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("symbol", sa.String(), nullable=False),
            sa.Column("side", sa.String(), nullable=False),
            sa.Column("product", sa.String(), nullable=False),
            sa.Column("order_type", sa.String(), nullable=False),
            sa.Column("quantity", sa.Integer(), nullable=False),
            sa.Column("limit_price", sa.Float(), nullable=True),
            sa.Column("trigger_price", sa.Float(), nullable=True),
            sa.Column("stop_loss", sa.Float(), nullable=True),
            sa.Column("target", sa.Float(), nullable=True),
            sa.Column("parent_id", sa.Integer(), nullable=True),
            sa.Column("oco_group", sa.String(), nullable=True),
            sa.Column("status", sa.String(), nullable=False),
            sa.Column("session_date", sa.String(), nullable=False),
            sa.Column("is_amo", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("fill_price", sa.Float(), nullable=True),
            sa.Column("filled_at", sa.DateTime(), nullable=True),
            sa.Column("charges", sa.Float(), nullable=False, server_default="0"),
            sa.Column("reserved_cash", sa.Float(), nullable=False, server_default="0"),
            sa.Column("realized_pnl", sa.Float(), nullable=True),
            sa.Column("reason", sa.String(), nullable=True),
            sa.Column("source", sa.String(), nullable=False, server_default="manual"),
            sa.Column("idea_id", sa.Integer(), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
        )
        for col in ("id", "user_id", "symbol", "parent_id", "oco_group", "status", "created_at"):
            op.create_index(f"ix_practice_orders_{col}", "practice_orders", [col])
    if "practice_positions" not in tables:
        op.create_table(
            "practice_positions",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("symbol", sa.String(), nullable=False),
            sa.Column("product", sa.String(), nullable=False),
            sa.Column("quantity", sa.Integer(), nullable=False),
            sa.Column("avg_price", sa.Float(), nullable=False),
            sa.Column("realized_pnl", sa.Float(), nullable=False, server_default="0"),
            sa.Column("charges", sa.Float(), nullable=False, server_default="0"),
            sa.Column("opened_at", sa.DateTime(), nullable=True),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
            sa.UniqueConstraint("user_id", "symbol", "product", name="uq_practice_position"),
        )
        op.create_index("ix_practice_positions_id", "practice_positions", ["id"])
        op.create_index("ix_practice_positions_user_id", "practice_positions", ["user_id"])
    if "practice_snapshots" not in tables:
        op.create_table(
            "practice_snapshots",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("date", sa.String(), nullable=False),
            sa.Column("equity", sa.Float(), nullable=False),
            sa.Column("cash", sa.Float(), nullable=False),
            sa.UniqueConstraint("user_id", "date", name="uq_practice_snapshot"),
        )
        op.create_index("ix_practice_snapshots_id", "practice_snapshots", ["id"])
        op.create_index("ix_practice_snapshots_user_id", "practice_snapshots", ["user_id"])


def downgrade() -> None:
    for table in ("practice_snapshots", "practice_positions", "practice_orders", "practice_accounts"):
        op.drop_table(table)

"""Agent lessons: rules learned from losing trades, and shadow ideas that keep testing them.

Revision ID: 0006
Revises: 0005
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0006"
down_revision: Union[str, None] = "0005"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if "agent_lessons" not in set(inspector.get_table_names()):
        op.create_table(
            "agent_lessons",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("key", sa.String(), nullable=False, unique=True),
            sa.Column("status", sa.String(), nullable=False),
            sa.Column("stats", sa.JSON(), nullable=True),
            sa.Column("times_applied", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("note", sa.Text(), nullable=True),
            sa.Column("activated_at", sa.DateTime(), nullable=True),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
        )
        op.create_index("ix_agent_lessons_id", "agent_lessons", ["id"])
    columns = {c["name"] for c in inspector.get_columns("trade_ideas")}
    if "shadow" not in columns:
        with op.batch_alter_table("trade_ideas") as batch:
            batch.add_column(sa.Column("shadow", sa.Boolean(), nullable=False, server_default=sa.false()))
        op.create_index("ix_trade_ideas_shadow", "trade_ideas", ["shadow"])


def downgrade() -> None:
    op.drop_index("ix_trade_ideas_shadow", table_name="trade_ideas")
    with op.batch_alter_table("trade_ideas") as batch:
        batch.drop_column("shadow")
    op.drop_table("agent_lessons")

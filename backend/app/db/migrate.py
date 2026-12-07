"""Bring any database to the current schema.

- Empty database: `alembic upgrade head`.
- Legacy database (tables created by the old `create_all` + hand-written ALTERs, no
  `alembic_version`): adopt it once - rename price_alerts to alert_rules, create missing
  tables, add missing columns - then stamp the baseline and upgrade to head.
- Managed database: `alembic upgrade head`.

Run it with `python -m app.db.migrate` (also called at app startup).
"""
import logging
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import inspect, text
from sqlalchemy.engine import Connection
from sqlalchemy.schema import CreateColumn

import models  # noqa: F401
import models_ipo  # noqa: F401
from app.db.session import Base, engine

log = logging.getLogger("stockpulse.migrate")
BACKEND_DIR = Path(__file__).resolve().parents[2]
BASELINE_REVISION = "0001"


def _alembic_config(connection: Connection) -> Config:
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    cfg.attributes["connection"] = connection
    cfg.attributes["configure_logger"] = False
    return cfg


def _adopt_legacy_schema(conn: Connection) -> None:
    inspector = inspect(conn)
    tables = set(inspector.get_table_names())
    if "price_alerts" in tables and "alert_rules" not in tables:
        log.info("Renaming legacy table price_alerts -> alert_rules")
        conn.execute(text("ALTER TABLE price_alerts RENAME TO alert_rules"))
    # Create tables that did not exist yet (notifications, job_runs, ...).
    Base.metadata.create_all(bind=conn)
    inspector = inspect(conn)
    for table in Base.metadata.sorted_tables:
        existing = {c["name"] for c in inspector.get_columns(table.name)}
        for column in table.columns:
            if column.name in existing:
                continue
            column_sql = str(CreateColumn(column).compile(dialect=conn.dialect))
            if not column.nullable and column.server_default is None:
                # Older SQLite cannot add NOT NULL without a default; keep it nullable.
                column_sql = column_sql.replace(" NOT NULL", "")
            log.info("Adding column %s.%s", table.name, column.name)
            conn.execute(text(f'ALTER TABLE "{table.name}" ADD COLUMN {column_sql}'))
    # Indexes: drop ones named after the old table, then create every index the models declare.
    inspector = inspect(conn)
    for table in Base.metadata.sorted_tables:
        present = {ix["name"] for ix in inspector.get_indexes(table.name)}
        for name in present:
            if name and name.startswith("ix_price_alerts_"):
                conn.execute(text(f'DROP INDEX IF EXISTS "{name}"'))
        for index in table.indexes:
            if index.name not in present:
                index.create(bind=conn, checkfirst=True)


def ensure_schema() -> str:
    with engine.begin() as conn:
        tables = set(inspect(conn).get_table_names())
        cfg = _alembic_config(conn)
        if tables and "alembic_version" not in tables:
            log.info("Adopting legacy database into Alembic")
            _adopt_legacy_schema(conn)
            command.stamp(cfg, BASELINE_REVISION)
            state = "adopted"
        else:
            state = "upgraded" if tables else "created"
        command.upgrade(cfg, "head")
    return state


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    print(f"Schema {ensure_schema()}.")

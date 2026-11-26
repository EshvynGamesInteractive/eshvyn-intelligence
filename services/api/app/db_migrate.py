"""Keep the native SQLite dev database in step with the models without losing data.

Production/Docker runs `alembic upgrade head`. Native SQLite databases created earlier with
`create_all` have no alembic_version table, so on startup we:
  1. create missing tables,
  2. add missing columns (nullable or with a scalar default) via ALTER TABLE ADD COLUMN,
  3. stamp the Alembic head so later migrations apply normally.
Nothing is dropped or rewritten.
"""
from __future__ import annotations

import logging
from pathlib import Path

from sqlalchemy import inspect, text

from app.db import Base, engine

log = logging.getLogger("eshvyn.migrate")
ROOT = Path(__file__).resolve().parents[3]


def _ddl_default(col) -> str:
    d = col.server_default
    if d is not None and getattr(d, "arg", None) is not None:
        arg = d.arg if isinstance(d.arg, str) else str(d.arg.text if hasattr(d.arg, "text") else d.arg)
        return f" DEFAULT {arg if arg.startswith(chr(39)) else repr(arg)}"
    default = col.default.arg if col.default is not None and not callable(col.default.arg) else None
    if isinstance(default, bool):
        return f" DEFAULT {int(default)}"
    if isinstance(default, (int, float)):
        return f" DEFAULT {default}"
    if isinstance(default, str):
        return " DEFAULT '" + default.replace("'", "''") + "'"
    return ""


def reconcile_sqlite() -> list:
    import app.models  # noqa: F401
    changes = []
    Base.metadata.create_all(engine)
    insp = inspect(engine)
    with engine.begin() as conn:
        for table in Base.metadata.sorted_tables:
            existing = {c["name"] for c in insp.get_columns(table.name)}
            for col in table.columns:
                if col.name in existing:
                    continue
                ddl = f'ALTER TABLE "{table.name}" ADD COLUMN "{col.name}" {col.type.compile(engine.dialect)}{_ddl_default(col)}'
                conn.execute(text(ddl))
                changes.append(f"{table.name}.{col.name}")
    if changes:
        log.warning("added missing columns: %s", ", ".join(changes))
    _stamp_head()
    return changes


def _stamp_head() -> None:
    from alembic import command
    from alembic.config import Config
    cfg = Config(str(ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(ROOT / "database" / "migrations"))
    cfg.set_main_option("sqlalchemy.url", str(engine.url))
    command.stamp(cfg, "head")

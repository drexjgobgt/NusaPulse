"""DuckDB connection + schema bootstrap."""
from __future__ import annotations

import threading

import duckdb

from config import settings

SCHEMA_SQL = settings.ROOT / "sql" / "01_init_schema.sql"

# DuckDB cannot mix read-only and read-write connections to one file. Every
# process that touches the warehouse shares this lock, but network work stays
# outside it so a slow source does not block Ask Data or the snapshot reader.
warehouse_lock = threading.Lock()


def connect(read_only: bool = False) -> duckdb.DuckDBPyConnection:
    settings.DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    return duckdb.connect(str(settings.DB_PATH), read_only=read_only)


def init_schema(con: duckdb.DuckDBPyConnection) -> None:
    con.execute(SCHEMA_SQL.read_text(encoding="utf-8"))


def upsert(con, table: str, df, columns: list[str], conflict: list[str]) -> int:
    """Idempotent INSERT ... ON CONFLICT DO UPDATE (FR-01)."""
    if df.empty:
        return 0
    frame = df[columns].copy()
    con.register("_upsert_df", frame)
    updates = ", ".join(f"{c} = EXCLUDED.{c}" for c in columns if c not in conflict)
    action = f"DO UPDATE SET {updates}" if updates else "DO NOTHING"
    sql = (
        f"INSERT INTO {table} ({', '.join(columns)}) "
        f"SELECT {', '.join(columns)} FROM _upsert_df "
        f"ON CONFLICT ({', '.join(conflict)}) {action}"
    )
    con.execute(sql)
    con.unregister("_upsert_df")
    return len(frame)

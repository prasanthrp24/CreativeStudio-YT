"""Database engine and sessions.

SQLite runs in WAL mode so the API can read while the worker writes. Foreign
keys are enforced and writers wait up to 5 s for a lock instead of failing.

Transactions that read and then write (the job queue) start with
``BEGIN IMMEDIATE`` and take the write lock at the start. Otherwise such a
transaction can fail with "database is locked" when another connection wrote
in between, and the busy timeout cannot help. Use ``write_session_factory``
for those; plain reads and insert-only writes use ``make_session_factory``.
Readers are never blocked by writers (WAL).
"""

from pathlib import Path
from sqlite3 import Connection as SQLiteConnection
from typing import Any

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session, sessionmaker

from creatorstudio_core.config import Settings

SQLITE_BUSY_TIMEOUT_MS = 5000


def _configure_sqlite(dbapi_connection: Any, _record: Any) -> None:
    if not isinstance(dbapi_connection, SQLiteConnection):
        return
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA journal_mode=WAL")
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.execute(f"PRAGMA busy_timeout={SQLITE_BUSY_TIMEOUT_MS}")
    cursor.execute("PRAGMA synchronous=NORMAL")
    cursor.close()
    # Let SQLAlchemy's "begin" event issue BEGIN instead of the sqlite3 driver.
    dbapi_connection.isolation_level = None


_BEGIN_MODES = {"DEFERRED", "IMMEDIATE"}


def _begin(connection: Any) -> None:
    mode = connection.get_execution_options().get("sqlite_begin", "DEFERRED")
    if mode not in _BEGIN_MODES:
        raise ValueError(f"unsupported sqlite_begin mode: {mode}")
    connection.exec_driver_sql(f"BEGIN {mode}")


def create_db_engine(url: str) -> Engine:
    """Create an engine. For SQLite files, the parent folder is created first."""
    parsed = make_url(url)
    connect_args: dict[str, Any] = {}
    if parsed.get_backend_name() == "sqlite":
        connect_args = {"check_same_thread": False, "timeout": SQLITE_BUSY_TIMEOUT_MS / 1000}
        if parsed.database and parsed.database != ":memory:":
            Path(parsed.database).parent.mkdir(parents=True, exist_ok=True)
    engine = create_engine(url, connect_args=connect_args)
    if parsed.get_backend_name() == "sqlite":
        event.listen(engine, "connect", _configure_sqlite)
        event.listen(engine, "begin", _begin)
    return engine


def engine_from_settings(settings: Settings) -> Engine:
    return create_db_engine(settings.resolved_database_url())


def make_session_factory(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(bind=engine, expire_on_commit=False)


def write_session_factory(engine: Engine) -> sessionmaker[Session]:
    """Sessions whose transactions take the write lock immediately (SQLite)."""
    immediate = engine.execution_options(sqlite_begin="IMMEDIATE")
    return sessionmaker(bind=immediate, expire_on_commit=False)

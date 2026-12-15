import time
from datetime import UTC, datetime
from pathlib import Path

import pytest
from alembic.autogenerate import compare_metadata
from alembic.runtime.migration import MigrationContext
from sqlalchemy import Engine, inspect, text
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm import Session, sessionmaker

from creatorstudio_core.config import Settings
from creatorstudio_core.db import migrate
from creatorstudio_core.db.__main__ import main as db_main
from creatorstudio_core.db.engine import (
    create_db_engine,
    engine_from_settings,
    write_session_factory,
)
from creatorstudio_core.db.models import ACTIVE_JOB_STATES, Base, Job, Project
from creatorstudio_core.jobs import JobQueue


def test_default_database_is_in_workspace(settings: Settings) -> None:
    url = settings.resolved_database_url()
    assert url == f"sqlite:///{settings.workspace_dir / 'db' / 'creatorstudio.sqlite3'}"


def test_sqlite_pragmas(migrated_engine: Engine) -> None:
    with migrated_engine.connect() as conn:
        assert conn.exec_driver_sql("PRAGMA journal_mode").scalar() == "wal"
        assert conn.exec_driver_sql("PRAGMA foreign_keys").scalar() == 1
        assert conn.exec_driver_sql("PRAGMA busy_timeout").scalar() == 5000


def test_upgrade_creates_tables_and_is_at_head(migrated_engine: Engine) -> None:
    tables = set(inspect(migrated_engine).get_table_names())
    assert {"projects", "jobs", "assets", "alembic_version"} <= tables
    assert migrate.current_revision(migrated_engine) == migrate.head_revision()
    migrate.ensure_up_to_date(migrated_engine)


def test_models_match_migrations(migrated_engine: Engine) -> None:
    """Fails if a model changed without a new migration."""
    with migrated_engine.connect() as conn:
        diff = compare_metadata(MigrationContext.configure(conn), Base.metadata)
    assert diff == []


def test_downgrade_to_base_removes_tables(migrated_engine: Engine) -> None:
    migrate.downgrade(migrated_engine, "base")
    assert set(inspect(migrated_engine).get_table_names()) == {"alembic_version"}
    migrate.upgrade(migrated_engine)  # and back up again
    assert "jobs" in inspect(migrated_engine).get_table_names()


def test_empty_database_is_not_ready(tmp_path: Path) -> None:
    engine = create_db_engine(f"sqlite:///{tmp_path / 'empty.sqlite3'}")
    with pytest.raises(migrate.DatabaseNotReadyError, match=r"creatorstudio_core\.db upgrade"):
        migrate.ensure_up_to_date(engine)
    engine.dispose()


def test_partial_unique_index_matches_active_states() -> None:
    index = next(i for i in Job.__table__.indexes if i.name == "uq_jobs_active_input")
    where = str(index.dialect_options["sqlite"]["where"])
    assert where == "state IN (" + ", ".join(f"'{s.value}'" for s in ACTIVE_JOB_STATES) + ")"


def test_datetimes_round_trip_as_utc(sessions: sessionmaker[Session]) -> None:
    created = datetime(2026, 5, 1, 12, 30, tzinfo=UTC)
    with sessions.begin() as s:
        s.add(Project(id="p1", title="T", created_at=created, updated_at=created))
    with sessions() as s:
        project = s.get(Project, "p1")
        assert project is not None
        assert project.created_at == created
        assert project.created_at.tzinfo is UTC


def test_naive_datetime_rejected(sessions: sessionmaker[Session]) -> None:
    with pytest.raises(Exception, match="naive datetime"), sessions.begin() as s:
        s.add(Project(title="T", created_at=datetime(2026, 1, 1)))


def test_check_constraints_enforced(sessions: sessionmaker[Session]) -> None:
    with pytest.raises(IntegrityError), sessions.begin() as s:
        s.add(Project(title="T", status="published"))
    with pytest.raises(IntegrityError), sessions.begin() as s:
        s.add(Project(title="T", target_duration_seconds=0))


def test_foreign_keys_enforced(sessions: sessionmaker[Session]) -> None:
    with pytest.raises(IntegrityError), sessions.begin() as s:
        s.add(Job(type="t", project_id="missing", input_hash="h"))


def test_cli_check_and_upgrade(
    settings: Settings, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("CS_WORKSPACE_DIR", str(settings.workspace_dir))
    assert db_main(["check"]) == 1
    assert "upgrade" in capsys.readouterr().err
    assert db_main(["upgrade"]) == 0
    assert db_main(["check"]) == 0
    assert db_main(["current"]) == 0
    assert capsys.readouterr().out.strip().endswith(str(migrate.head_revision()))
    engine = engine_from_settings(settings)
    with engine.connect() as conn:
        assert conn.execute(text("SELECT count(*) FROM jobs")).scalar() == 0
    engine.dispose()


def test_open_read_does_not_block_queue_write(
    migrated_engine: Engine, sessions: sessionmaker[Session]
) -> None:
    """An API request that read first must not lock out the queue (no deadlock)."""
    queue = JobQueue(migrated_engine)
    with sessions() as reader:
        reader.execute(text("SELECT count(*) FROM projects")).scalar()  # read tx stays open
        started = time.monotonic()
        queue.enqueue("t", {})
        assert time.monotonic() - started < 1


def test_write_sessions_begin_immediate(migrated_engine: Engine) -> None:
    """A second writer waits for the first instead of failing mid-transaction."""
    writer = write_session_factory(migrated_engine)
    with writer.begin() as first:
        first.execute(text("SELECT 1"))  # lock already held, even before writing
        other = create_db_engine(str(migrated_engine.url))
        try:
            with other.connect() as conn:
                conn.exec_driver_sql("PRAGMA busy_timeout=50")
                with pytest.raises(OperationalError, match="locked"):
                    conn.exec_driver_sql("BEGIN IMMEDIATE")
        finally:
            other.dispose()

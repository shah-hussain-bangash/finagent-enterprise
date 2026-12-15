"""Migration 0017 must not silently discard populated case-note tables."""

import importlib
import threading
import uuid
from typing import Any

import pytest
from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import text
from sqlalchemy.exc import OperationalError
from sqlalchemy.schema import CreateSchema, DropSchema

from finagent.database.session import get_engine

pytestmark = pytest.mark.integration


@pytest.mark.parametrize("table", ["case_notes", "case_note_payloads"])
def test_populated_note_tables_block_downgrade(
    db_url: str, monkeypatch: pytest.MonkeyPatch, table: str
) -> None:
    migration = importlib.import_module("finagent.database.migrations.versions.0017_case_notes")
    with get_engine(db_url).begin() as connection:
        # Temporary tables shadow the real tables only on this test connection.
        connection.execute(text("CREATE TEMP TABLE case_notes (id integer) ON COMMIT DROP"))
        connection.execute(text("CREATE TEMP TABLE case_note_payloads (id integer) ON COMMIT DROP"))
        inserts = {
            "case_notes": "INSERT INTO case_notes VALUES (1)",
            "case_note_payloads": "INSERT INTO case_note_payloads VALUES (1)",
        }
        counts = {
            "case_notes": "SELECT count(*) FROM case_notes",
            "case_note_payloads": "SELECT count(*) FROM case_note_payloads",
        }
        connection.execute(text(inserts[table]))
        monkeypatch.setattr(migration, "op", Operations(MigrationContext.configure(connection)))
        with pytest.raises(RuntimeError, match="Cannot downgrade 0017"):
            migration.downgrade()
        assert connection.execute(text(counts[table])).scalar_one() == 1
        assert connection.execute(text("SELECT to_regclass('pg_temp.case_notes') IS NOT NULL")).scalar_one()
        assert connection.execute(
            text("SELECT to_regclass('pg_temp.case_note_payloads') IS NOT NULL")
        ).scalar_one()


def test_empty_note_tables_can_be_downgraded(db_url: str, monkeypatch: pytest.MonkeyPatch) -> None:
    migration = importlib.import_module("finagent.database.migrations.versions.0017_case_notes")
    with get_engine(db_url).begin() as connection:
        connection.execute(text("CREATE TEMP TABLE case_notes (id integer) ON COMMIT DROP"))
        connection.execute(text("CREATE TEMP TABLE case_note_payloads (id integer) ON COMMIT DROP"))
        monkeypatch.setattr(migration, "op", Operations(MigrationContext.configure(connection)))
        migration.downgrade()
        assert connection.execute(text("SELECT to_regclass('pg_temp.case_notes') IS NULL")).scalar_one()
        assert connection.execute(
            text("SELECT to_regclass('pg_temp.case_note_payloads') IS NULL")
        ).scalar_one()


def test_concurrent_note_insert_cannot_race_empty_downgrade(
    db_url: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    migration = importlib.import_module("finagent.database.migrations.versions.0017_case_notes")
    engine = get_engine(db_url)
    schema = f"test_note_guard_{uuid.uuid4().hex}"
    reached_drop = threading.Event()
    continue_drop = threading.Event()
    failures: list[BaseException] = []

    with engine.begin() as connection:
        connection.execute(CreateSchema(schema))
        connection.execute(text("SELECT set_config('search_path', :schema, true)"), {"schema": schema})
        connection.execute(text("CREATE TABLE case_notes (id integer)"))
        connection.execute(text("CREATE TABLE case_note_payloads (id integer)"))

    class PausedOperations:
        def __init__(self, operations: Operations) -> None:
            self.operations = operations

        def execute(self, statement: Any) -> Any:
            return self.operations.execute(statement)

        def get_bind(self) -> Any:
            return self.operations.get_bind()

        def drop_table(self, name: str) -> None:
            if not reached_drop.is_set():
                reached_drop.set()
                if not continue_drop.wait(10):
                    raise TimeoutError("Concurrent writer did not complete")
            self.operations.drop_table(name)

    def downgrade() -> None:
        try:
            with engine.begin() as connection:
                connection.execute(
                    text("SELECT set_config('search_path', :schema, true)"), {"schema": schema}
                )
                monkeypatch.setattr(
                    migration, "op", PausedOperations(Operations(MigrationContext.configure(connection)))
                )
                migration.downgrade()
        except BaseException as error:
            failures.append(error)
            reached_drop.set()

    worker = threading.Thread(target=downgrade, daemon=True)
    worker.start()
    blocked = False
    try:
        assert reached_drop.wait(10), "Downgrade did not reach table removal"
        assert not failures, failures
        try:
            with engine.begin() as connection:
                connection.execute(
                    text("SELECT set_config('search_path', :schema, true)"), {"schema": schema}
                )
                connection.execute(text("SET LOCAL lock_timeout = '750ms'"))
                connection.execute(text("INSERT INTO case_notes VALUES (1)"))
        except OperationalError as error:
            blocked = getattr(error.orig, "sqlstate", None) == "55P03"
    finally:
        continue_drop.set()
        worker.join(timeout=15)
        if not worker.is_alive():
            with engine.begin() as connection:
                connection.execute(DropSchema(schema, cascade=True))
    assert not worker.is_alive(), "Downgrade worker did not stop"
    assert not failures, failures
    assert blocked, "A concurrent note was inserted after the emptiness check"

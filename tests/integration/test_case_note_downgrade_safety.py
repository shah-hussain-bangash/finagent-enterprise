"""Migration 0017 must not silently discard populated case-note tables."""

import importlib

import pytest
from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import text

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

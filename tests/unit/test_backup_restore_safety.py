"""The local restore helper must not replace existing databases."""

import subprocess
from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import patch

import pytest
from scripts import backup_restore


def test_backup_does_not_overwrite_an_existing_dump(tmp_path: Path) -> None:
    with (
        patch.object(backup_restore, "ROOT", tmp_path),
        patch.object(backup_restore, "_run") as run,
        patch.object(backup_restore, "datetime") as clock,
    ):
        clock.now.return_value = datetime(2030, 1, 1, tzinfo=UTC)
        path = backup_restore.backup()
        path.write_bytes(b"existing synthetic backup")
        run.reset_mock()
        with pytest.raises(FileExistsError):
            backup_restore.backup()
        run.assert_not_called()
        assert path.read_bytes() == b"existing synthetic backup"


def test_failed_backup_does_not_publish_partial_dump(tmp_path: Path) -> None:
    def fail_after_write(argv: list[str], **kwargs: object) -> None:
        kwargs["stdout"].write(b"partial synthetic dump")  # type: ignore[union-attr]
        raise subprocess.CalledProcessError(1, argv)

    with (
        patch.object(backup_restore, "ROOT", tmp_path),
        patch.object(backup_restore, "_run", side_effect=fail_after_write),
        pytest.raises(subprocess.CalledProcessError),
    ):
        backup_restore.backup()
    assert list((tmp_path / "var" / "backups").iterdir()) == []


def test_backup_race_never_replaces_existing_dump(tmp_path: Path) -> None:
    original_exists = Path.exists

    def concurrent_backup(path: Path) -> bool:
        if path.suffix == ".dump":
            # Another writer creates the final path just after our check.
            path.write_bytes(b"another synthetic backup")
            return False
        return original_exists(path)

    with (
        patch.object(backup_restore, "ROOT", tmp_path),
        patch.object(backup_restore, "_run"),
        patch.object(Path, "exists", autospec=True, side_effect=concurrent_backup),
        pytest.raises(FileExistsError),
    ):
        backup_restore.backup()
    paths = list((tmp_path / "var" / "backups").iterdir())
    assert len(paths) == 1 and paths[0].read_bytes() == b"another synthetic backup"


def test_restore_stops_on_sql_error_and_warns_about_new_target(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    dump = tmp_path / "synthetic.dump"
    dump.write_bytes(b"synthetic archive")
    failure = subprocess.CalledProcessError(1, "pg_restore")
    with (
        patch.object(backup_restore, "_run", side_effect=[None, failure]) as run,
        pytest.raises(subprocess.CalledProcessError),
    ):
        backup_restore.restore(dump, "synthetic_new_target")
    assert run.call_count == 2
    command = run.call_args.args[0]
    assert "pg_restore" in command and "--exit-on-error" in command
    assert "DROP DATABASE" not in str(run.call_args_list)
    assert "synthetic_new_target may be incomplete; it was not deleted" in capsys.readouterr().err


def test_existing_target_is_never_dropped_or_restored() -> None:
    with (
        patch.object(Path, "is_file", return_value=True),
        patch.object(backup_restore, "_run", side_effect=subprocess.CalledProcessError(1, "psql")) as run,
        pytest.raises(subprocess.CalledProcessError),
    ):
        backup_restore.restore(Path("sample.dump"), "existing_restore_target")
    assert run.call_count == 1
    assert run.call_args.args[0][-1] == 'CREATE DATABASE "existing_restore_target" OWNER finagent'
    assert "DROP DATABASE" not in str(run.call_args)


@pytest.mark.parametrize("target", ["finagent", "postgres", "finagent_test", "x" * 64, 'x";DROP', "é"])
def test_invalid_or_protected_targets_are_rejected(target: str) -> None:
    with patch.object(backup_restore, "_run") as run, pytest.raises(SystemExit):
        backup_restore.restore(Path("missing.dump"), target)
    run.assert_not_called()


def test_missing_backup_does_not_create_database() -> None:
    with (
        patch.object(Path, "is_file", return_value=False),
        patch.object(backup_restore, "_run") as run,
        pytest.raises(SystemExit, match="backup file"),
    ):
        backup_restore.restore(Path("missing.dump"), "new_target")
    run.assert_not_called()

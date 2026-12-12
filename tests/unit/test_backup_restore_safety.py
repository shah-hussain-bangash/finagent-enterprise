"""The local restore helper must not replace existing databases."""

import subprocess
from pathlib import Path
from unittest.mock import patch

import pytest
from scripts import backup_restore


def test_backup_does_not_overwrite_an_existing_dump() -> None:
    with (
        patch.object(Path, "mkdir"),
        patch.object(Path, "open", side_effect=FileExistsError) as open_dump,
        patch.object(backup_restore, "_run") as run,
        pytest.raises(FileExistsError),
    ):
        backup_restore.backup()
    assert open_dump.call_args.args == ("xb",)
    run.assert_not_called()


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

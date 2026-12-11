"""The documented local setup works on a checkout without an existing .env."""

from pathlib import Path
from unittest.mock import patch

from scripts import tasks


def test_setup_copies_example_and_preserves_existing_environment(tmp_path: Path) -> None:
    example = tasks.ROOT / ".env.example"
    assert example.is_file(), "The checkout must include the local configuration example"
    (tmp_path / ".env.example").write_bytes(example.read_bytes())
    with patch.object(tasks, "ROOT", tmp_path), patch.object(tasks, "run") as install:
        tasks.setup()
        install.assert_called_once_with(
            tasks.PY, "-m", "pip", "install", "-c", "requirements.lock", "-e", ".[dev]"
        )
        assert (tmp_path / ".env").read_bytes() == example.read_bytes()
        (tmp_path / ".env").write_text("SYNTHETIC_EXISTING=preserve\n", encoding="utf-8")
        tasks.setup()
        assert (tmp_path / ".env").read_text(encoding="utf-8") == "SYNTHETIC_EXISTING=preserve\n"

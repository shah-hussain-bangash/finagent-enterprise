from __future__ import annotations

import subprocess
import sys
import time
from pathlib import Path

import pytest
import yaml
from scripts import mutation_check


@pytest.mark.parametrize("original", [b"first\nsecond\n", b"first\r\nsecond\r\n"])
def test_timeout_restores_original_bytes_and_stops(monkeypatch, tmp_path: Path, original: bytes) -> None:  # type: ignore[no-untyped-def]
    source = tmp_path / "source.py"
    source.write_bytes(original)
    (tmp_path / "tests").mkdir()
    entries = [
        {"id": "first", "file": "source.py", "find": "first", "replace": "changed", "tests": ["unused"]},
        {"id": "second", "file": "source.py", "find": "second", "replace": "changed", "tests": ["unused"]},
    ]
    (tmp_path / "tests" / "mutations.yaml").write_text(yaml.safe_dump(entries), encoding="utf-8")
    calls = []

    def timeout(command, *, cwd, timeout):  # type: ignore[no-untyped-def]
        calls.append(command)
        normalized = original.replace(b"\r\n", b"\n").replace(b"\r", b"\n")
        assert source.read_bytes() == normalized.replace(b"first", b"changed")
        raise subprocess.TimeoutExpired(command, timeout)

    monkeypatch.setattr(mutation_check, "ROOT", tmp_path)
    monkeypatch.setattr(mutation_check, "run_test", timeout)
    assert mutation_check.main([]) == 1
    assert source.read_bytes() == original
    assert len(calls) == 1


def test_timed_out_process_tree_cannot_keep_running(tmp_path: Path) -> None:
    marker = tmp_path / "child-ran"
    ready = tmp_path / "child-ready"
    child = (
        f"import time; from pathlib import Path; Path({str(ready)!r}).write_text('ready'); "
        f"time.sleep(2); Path({str(marker)!r}).write_text('ran')"
    )
    parent = f"import subprocess,sys,time; subprocess.Popen([sys.executable,'-c',{child!r}]); time.sleep(30)"
    start = time.monotonic()
    with pytest.raises(subprocess.TimeoutExpired):
        mutation_check.run_test([sys.executable, "-c", parent], cwd=tmp_path, timeout=1.0)
    assert time.monotonic() - start < 15
    assert ready.exists(), "child did not start before timeout"
    time.sleep(2.2)
    assert not marker.exists()


@pytest.mark.parametrize("original", [b"first\nsecond\n", b"first\r\nsecond\r\n", b"first\rsecond\r"])
def test_multiline_mutation_matches_and_restores_original_bytes(
    monkeypatch, tmp_path: Path, original: bytes
) -> None:  # type: ignore[no-untyped-def]
    source = tmp_path / "source.py"
    source.write_bytes(original)
    (tmp_path / "tests").mkdir()
    entries = [
        {
            "id": "multiline",
            "control": "synthetic multiline",
            "file": "source.py",
            "find": "first\nsecond",
            "replace": "changed",
            "tests": ["unused"],
        }
    ]
    (tmp_path / "tests" / "mutations.yaml").write_text(yaml.safe_dump(entries), encoding="utf-8")

    def caught(command, *, cwd, timeout):  # type: ignore[no-untyped-def]
        assert source.read_bytes() == b"changed\n"
        report = next(arg.removeprefix("--junitxml=") for arg in command if arg.startswith("--junitxml="))
        Path(report).write_text(
            '<testsuite tests="1" failures="1" errors="0" skipped="0"/>', encoding="utf-8"
        )
        return 1, "synthetic assertion failure"

    monkeypatch.setattr(mutation_check, "ROOT", tmp_path)
    monkeypatch.setattr(mutation_check, "run_test", caught)
    assert mutation_check.main([]) == 0
    assert source.read_bytes() == original

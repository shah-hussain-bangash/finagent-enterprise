"""Control mutation checks (CLAUDE.md "break it, confirm a test fails, restore it").

Each entry in tests/mutations.yaml names a source file, an exact snippet that implements a control,
a replacement that disables it, and the tests expected to catch it. For each mutation the file is
patched, the tests run, and the original is ALWAYS restored (even on Ctrl-C). A mutation that no
test catches ("SURVIVED") makes the script exit non-zero.

Usage: python scripts/mutation_check.py [mutation-id ...]
"""

from __future__ import annotations

import contextlib
import os
import signal
import subprocess
import sys
import tempfile
from pathlib import Path

import yaml
from defusedxml import ElementTree
from defusedxml.common import DefusedXmlException

ROOT = Path(__file__).resolve().parents[1]
TEST_TIMEOUT_SECONDS = 120


def classify_result(returncode: int, report: Path) -> str:
    """Accept only executed, error-free tests as evidence of a caught or surviving mutation."""
    try:
        root = ElementTree.parse(report).getroot()
        suites = list(root.iter("testsuite"))
        if not suites:
            return "ERROR"
        counts = {
            name: sum(int(suite.attrib.get(name, "0")) for suite in suites)
            for name in ("tests", "failures", "errors", "skipped")
        }
        if counts["tests"] < 1 or counts["errors"] or counts["skipped"]:
            return "ERROR"
        if returncode == 1 and counts["failures"] > 0:
            return "CAUGHT"
        if returncode == 0 and counts["failures"] == 0:
            return "SURVIVED"
    except (OSError, ValueError, ElementTree.ParseError, DefusedXmlException):
        pass
    return "ERROR"


def select_mutations(mutations: list[dict], selected: list[str]) -> list[dict]:
    """Reject empty or unknown selections before modifying any source files."""
    if not mutations:
        raise ValueError("Mutation catalog is empty")
    unknown = set(selected) - {m["id"] for m in mutations}
    if unknown:
        raise ValueError(f"Unknown mutation IDs: {', '.join(sorted(unknown))}")
    return [m for m in mutations if m["id"] in selected] if selected else mutations


def run_test(command: list[str], *, cwd: Path, timeout: float) -> tuple[int, str]:
    """Bound a test run and terminate its process group when it times out."""
    with tempfile.TemporaryFile(mode="w+t", encoding="utf-8", errors="replace") as output:
        options = (
            {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP}
            if os.name == "nt"
            else {"start_new_session": True}
        )
        proc = subprocess.Popen(  # noqa: S603 - callers supply a fixed command
            command, cwd=cwd, stdout=output, stderr=subprocess.STDOUT, **options
        )
        try:
            proc.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            if os.name == "nt":
                taskkill = Path(os.environ["SYSTEMROOT"]) / "System32" / "taskkill.exe"
                with contextlib.suppress(subprocess.TimeoutExpired):
                    subprocess.run(  # noqa: S603 - fixed executable and spawned PID
                        [str(taskkill), "/PID", str(proc.pid), "/T", "/F"],
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                        check=False,
                        timeout=10,
                    )
            else:
                with contextlib.suppress(ProcessLookupError):
                    os.killpg(proc.pid, signal.SIGKILL)
            if proc.poll() is None:
                proc.kill()
            proc.wait(timeout=10)
            raise
        output.seek(0)
        return proc.returncode, output.read()


def main(selected: list[str]) -> int:
    catalog = yaml.safe_load((ROOT / "tests/mutations.yaml").read_text(encoding="utf-8"))
    try:
        mutations = select_mutations(catalog, selected)
    except ValueError as exc:
        print(f"[ERROR]    {exc}")
        return 1
    survived: list[str] = []
    for m in mutations:
        path = ROOT / m["file"]
        original_bytes = path.read_bytes()
        # Mutation snippets use YAML newlines; match them independently of the
        # source file's line endings while restoring the exact original bytes.
        original = original_bytes.decode("utf-8").replace("\r\n", "\n").replace("\r", "\n")
        if original.count(m["find"]) != 1:
            print(f"[ERROR]    {m['id']}: snippet not found exactly once in {m['file']}")
            survived.append(m["id"])
            continue
        with tempfile.TemporaryDirectory(prefix="finagent-mutation-") as temp_dir:
            report = Path(temp_dir) / "result.xml"
            try:
                path.write_bytes(original.replace(m["find"], m["replace"]).encode("utf-8"))
                returncode, stdout = run_test(
                    [
                        sys.executable,
                        "-m",
                        "pytest",
                        "-q",
                        "-p",
                        "no:warnings",
                        "-x",
                        f"--junitxml={report}",
                        *m["tests"],
                    ],
                    cwd=ROOT,
                    timeout=TEST_TIMEOUT_SECONDS,
                )
            except subprocess.TimeoutExpired:
                print(f"[ERROR]    {m['id']}: test exceeded {TEST_TIMEOUT_SECONDS} seconds")
                return 1
            finally:
                path.write_bytes(original_bytes)
            status = classify_result(returncode, report)
        summary = (stdout.strip().splitlines() or ["(no output)"])[-1]
        print(f"[{status:8}] {m['id']}: {m['control']} -> {summary}")
        if status != "CAUGHT":
            survived.append(m["id"])
    print(f"\n{len(mutations) - len(survived)}/{len(mutations)} mutations caught")
    return 1 if survived else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))

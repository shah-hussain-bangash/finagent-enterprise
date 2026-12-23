"""LOCAL backup/restore helper using the compose `postgres` container (no host pg_dump needed).

    python scripts/backup_restore.py backup
    python scripts/backup_restore.py restore var/backups/finagent-<utc>.dump [--target finagent_restore_check]

Restore always goes into a NEW database (refuses the live `finagent` database), runs migrations and
verifies every tenant's audit hash chain. Credentials are the local compose ones; nothing is printed.
"""

from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
import tempfile
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
DOCKER = ["docker", "compose", "exec", "-T", "postgres"]


def _run(argv: list[str], **kw: Any) -> None:
    subprocess.run(argv, check=True, cwd=ROOT, **kw)  # noqa: S603 - fixed argv built in this file


def backup() -> Path:
    out = ROOT / "var" / "backups" / f"finagent-{datetime.now(UTC):%Y%m%dT%H%M%SZ}.dump"
    out.parent.mkdir(parents=True, exist_ok=True)
    # Write under a temporary name so an interrupted dump cannot look complete.
    # The hard link publishes atomically without replacing an existing backup,
    # including when another process wins the race after the preliminary check.
    if out.exists():
        raise FileExistsError(out)
    with tempfile.TemporaryDirectory(prefix=".finagent-backup-", dir=out.parent) as staging:
        staged = Path(staging) / "backup.partial"
        with staged.open("xb") as fh:
            _run([*DOCKER, "pg_dump", "-U", "finagent", "-Fc", "finagent"], stdout=fh)
        os.link(staged, out)
    print(f"backup written: {out} ({out.stat().st_size} bytes)")
    return out


def _verify_same_server(port: str) -> None:
    """Fail closed unless the Compose connection sees the held host session.

    This detects static configuration mistakes; it does not prevent the host
    endpoint changing after this check or authenticate a hostile local server.
    """
    if not port.isascii() or not port.isdecimal() or not 1 <= int(port) <= 65535:
        raise SystemExit("invalid local PostgreSQL port; no database was created")

    import psycopg

    marker = "finagent-restore-" + uuid.uuid4().hex
    try:
        with (
            psycopg.connect(
                host="127.0.0.1",
                port=int(port),
                dbname="postgres",
                user="finagent",
                password="finagent",
                application_name=marker,
                connect_timeout=5,
                autocommit=True,
            ) as connection,
            connection.cursor() as cursor,
        ):
            cursor.execute("SELECT pg_backend_pid()")
            row = cursor.fetchone()
            if row is None:
                raise SystemExit("could not verify PostgreSQL server; no database was created")
            pid = int(row[0])
            query = (
                "SELECT count(*) FROM pg_stat_activity "  # noqa: S608 - generated UUID and integer PID
                f"WHERE pid = {pid} AND application_name = '{marker}' "
                "AND usename = current_user AND datname = current_database()"
            )
            result = subprocess.run(  # noqa: S603 - fixed argv and generated marker
                [
                    *DOCKER,
                    "psql",
                    "-U",
                    "finagent",
                    "-d",
                    "postgres",
                    "-Atq",
                    "-v",
                    "ON_ERROR_STOP=1",
                    "-c",
                    query,
                ],
                check=True,
                cwd=ROOT,
                capture_output=True,
                text=True,
                timeout=10,
            )
    except (psycopg.Error, OSError, subprocess.SubprocessError, ValueError) as exc:
        raise SystemExit("could not verify PostgreSQL server; no database was created") from exc
    if result.stdout.strip() != "1":
        raise SystemExit("host and Compose PostgreSQL servers differ; no database was created")


def restore(dump: Path, target: str) -> None:
    if target in ("finagent", "postgres", "finagent_test") or not re.fullmatch(
        r"[A-Za-z_][A-Za-z0-9_]{0,62}", target
    ):
        raise SystemExit("refusing this target; choose a NEW database name (letters, digits, underscore)")
    if not dump.is_file():
        raise SystemExit("backup file is not available; no database was created")
    port = os.environ.get("FINAGENT_PG_HOST_PORT", "5432")
    _verify_same_server(port)
    psql = [*DOCKER, "psql", "-U", "finagent", "-d", "postgres", "-v", "ON_ERROR_STOP=1", "-c"]
    # CREATE fails atomically if the target exists; never delete an existing database.
    _run([*psql, f'CREATE DATABASE "{target}" OWNER finagent'])
    try:
        with dump.open("rb") as fh:
            _run(
                [*DOCKER, "pg_restore", "-U", "finagent", "-d", target, "--no-owner", "--exit-on-error"],
                stdin=fh,
            )
        url = f"postgresql+psycopg://finagent:finagent@127.0.0.1:{port}/{target}"
        env = {**os.environ, "FINAGENT_MIGRATION_DATABASE_URL": url, "FINAGENT_DATABASE_URL": url}
        _run([sys.executable, "-m", "alembic", "upgrade", "head"], env=env)
        from finagent.database.models import Tenant
        from finagent.database.session import session_factory, transaction
        from finagent.services.audit_service.writer import verify_chain

        with transaction(session_factory(url)) as s:
            for tenant in s.query(Tenant).all():
                ok = verify_chain(s, tenant.id)
                print(f"audit chain {tenant.slug}: {'OK' if ok else 'BROKEN'}")
                if not ok:
                    raise SystemExit(1)
        print(f"restored into {target}; re-apply holds/deletions recorded after the backup before use")
    except BaseException:
        print(
            f"restore failed: new database {target} may be incomplete; it was not deleted",
            file=sys.stderr,
        )
        raise


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("action", choices=["backup", "restore"])
    p.add_argument("dump", nargs="?")
    p.add_argument("--target", default="finagent_restore_check")
    a = p.parse_args()
    if a.action == "backup":
        backup()
    elif not a.dump:
        raise SystemExit("restore needs a dump file")
    else:
        restore(Path(a.dump), a.target)


if __name__ == "__main__":
    main()

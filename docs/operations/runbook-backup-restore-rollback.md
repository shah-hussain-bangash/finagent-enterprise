# Runbook: backup, restore, rollback

RPO/RTO are OPEN (SEC-D09); PROPOSED 4 h / 15 min. Nothing here has been exercised in Azure.

## Backup
- **Azure:** PostgreSQL Flexible Server automated backups (35 days PROPOSED, geo-redundant) and
  Storage versioning + soft delete (Terraform). Key Vault soft delete + purge protection.
- **Local:** `python scripts/backup_restore.py backup` writes `var/backups/finagent-<utc>.dump`
  (pg_dump custom format via the compose `postgres` container). Blob objects are encrypted with the
  data key; back up `var/blobs` together with the dump and keep the key separately. The helper
  refuses to overwrite a dump with the same timestamp; a failed dump must not be treated as a
  verified backup.

### Local consistency contract — quiescence required, not yet verified

The database dump and blob copy are separate operations; the helper does not create a coordinated snapshot or prevent writes. For a candidate consistent set, an operator must stop and drain all application, worker, retention and external writers that can change the database or blobs, confirm no transactions or blob operations remain in flight, and keep them stopped until both the database dump and encrypted blob copy finish. Record the maintenance window, database dump, blob inventory and the separately protected key version together. An uncoordinated or partially completed capture is not a verified recoverable backup. The helper does not enforce or verify these conditions, and the complete quiescent procedure has not yet been rehearsed. Concurrent-write backup is unsupported by this local procedure.

The deployed design references Key Vault, but an actual protected-key recovery path, access policy, version selection and independent recovery have not been verified. Never include the data key in the dump, blob copy, logs or evidence. A successful database restore alone does not prove that encrypted documents can be recovered.

## Restore (local, disposable target only)
The helper refuses protected or invalid target names and relies on PostgreSQL `CREATE DATABASE`
to fail if the target already exists; it does not drop an existing target. A local isolated
PostgreSQL check on 11 December 2026 confirmed an existing synthetic marker survived a refused
restore. A second isolated local check used current migrations and synthetic case, report and
snapshot rows. The backup helper produced a PostgreSQL dump; a manual `pg_restore` into a new
database preserved the report-to-snapshot link and stored content/hash fields. The hash fields
were synthetic markers, not recomputed content digests. The restored
schema accepted `alembic upgrade head`, and the application verified a one-event synthetic audit
chain. One small local dump took about 0.4 seconds and the `pg_restore` command took about 3.4
seconds, excluding migrations and verification; these are observations, not RPO/RTO guarantees.
On a separate restored copy, downgrading migration 0017 and reapplying it took about 2.2 and 2.3
seconds respectively; the synthetic report/snapshot link and one-event audit chain remained.
**Migration 0017 downgrade previously dropped case-note tables even when populated.** The current
migration code locks both tables and refuses the downgrade if either contains rows; with both empty,
it still drops the tables. A synthetic PostgreSQL regression checks that a concurrent note insert is
blocked between the empty check and table removal. Older copies of the migration lack this guard, and
this check does not make other downgrades or rolling application versions safe. Prefer a forward fix or a verified restore to a
new target when notes exist. A fresh PostgreSQL instance initially failed restore because the
`finagent_app` role referenced by backup grants was absent; provisioning that role before a new
restore target resolved the test. The source was the candidate based
on `f64a994` plus the restore-guard changes under review; no existing FinAgent database was used.

A later isolated Windows rehearsal on 11 December 2026 exercised the complete helper path at
candidate revision `f6e32d6512eaa4b06038439ee6d5a0220d0bad0a`: `backup` created a 272,402-byte
dump, and `restore` created a new database, ran migrations and reported both synthetic tenant
audit chains valid. A one-event synthetic audit record was present after restore. The source and
restored synthetic report content, stored marker hashes and snapshot reference matched; those
marker hashes were not recomputed content digests. A second restore to the same target failed as
expected, and the restored report remained present. This used one disposable local dataset and
an existing local application role.

A further isolated synthetic rehearsal backed up a database containing one document version,
copied its local AES-GCM encrypted object separately, and restored both to new locations. The
restored database's storage key and SHA-256 matched the decrypted synthetic document; an incorrect
key failed authentication. The test key existed only in the rehearsal process: this does not
verify key backup, rotation, or recovery. The database helper does not copy blobs, and the local
file copy does not establish a consistent backup under concurrent writes. Other migration
rollbacks, larger workloads, and recovery in the target environment remain unverified.

`python scripts/backup_restore.py restore var/backups/<file>.dump --target finagent_restore_check`
restores into a NEW database (never over the live one), then runs `alembic upgrade head` and the
audit hash-chain check. The local helper checks that its host-port connection and Compose connection
observe the same held PostgreSQL session before creating the target. A mismatch or inability to verify
stops the restore before target creation. This detects a static configuration error only: it does not
prevent a server or port mapping changing after the check, authenticate a hostile local server, or
replace operator control of the isolated restore environment. Before granting access to a restored copy, re-apply deletions and legal holds
recorded after the backup time (DIR-035, SPR-025). Verify `legal_holds` and `retention_rules`
against the authoritative current system. Document-content retention execution is blocked regardless
of the execution setting; evidence-payload execution is disabled by default. Case-note deletion is not implemented. Restoring a database
does not automatically reconcile deleted blob bytes, content in backups, or later legal holds.

### Additional synthetic Compose evidence

At candidate revision `7b2ff1b854681c8ea4389472e16d57e2b9753a33`, a disposable local PostgreSQL 16 Compose rehearsal ran the unmodified helper. It restored synthetic report links, document metadata and an audit chain; a separately copied encrypted blob matched the restored metadata. The document service, called directly with a synthetic reviewer context, returned the restored bytes and rejected a digest mismatch. Existing targets, truncated archives and a deliberately altered audit chain were rejected. The disposable project was removed.

A hold and a synthetic deletion made after capture were absent from the earlier restore. In a separate disposable restore, known synthetic events were manually simulated in deletion-then-hold order; an old download link was denied. These direct database and blob operations were not atomic and are not an approved deletion or replay procedure. The experiment did not recover authoritative events, verify independent key custody, exercise real sign-in or prove writer quiescence under production workloads. It used the same Windows account and the existing local Docker bridge; Azure remains unverified.

## Document retention recovery limitation

The legacy document-content execution code deletes external blobs before its database transaction commits.
A code-level guard now blocks this path even when the execution setting is enabled. If the guard were
removed without a redesign, a later operation or commit failure could roll back database updates and audit events even though
the blob is already gone. Repeating an idempotent delete does not recover the bytes or prove an audit
record was committed. If a hold is placed after such a failure, it cannot restore the missing content.
Keep retention execution disabled until an approved reconciliation design, audit evidence, backup
treatment and concurrent-hold behavior have been implemented and verified for the deployment.
Do not treat this local runbook as an approved production recovery procedure.

## Application rollback — proposed, not verified
1. A previously built image and `helm rollback finagent <revision>` are possible application rollback
   mechanisms, but an end-to-end rollback and the earlier application's compatibility with the current
   schema have not been verified. Image immutability, availability and deployment behavior must be
   established in the target environment. The API/worker refuse to resume runs whose checkpoint graph
   version differs (HUMAN_REVIEW, no silent replay).
2. Treat database migrations as forward-only in shared environments. A base-to-head migration test
   validates upgrades, not downgrades. Migration 0017's downgrade drops case-note tables and is not a
   data-preserving rollback. Other downgrade paths are unverified and are for disposable testing only.
3. AI configuration rollback: `POST /api/v1/admin/config-versions/{id}/rollback` re-promotes an earlier
   evaluated configuration (lineage kept).
4. Containment (SPR-050): disable the write flag (`PUT /api/v1/admin/feature-flags/case_status_write`)
   and stop workers; evidence, decisions and the effect ledger are preserved.

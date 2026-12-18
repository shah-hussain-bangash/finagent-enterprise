# ADR-0031: Durable document-retention reconciliation

Status: **Proposed; not implemented or approved.**

Development note: a metadata-only current-object presence probe is implemented locally, but is not
connected to retention execution or reconciliation. A local missing root and an Azure missing or
unavailable response return UNKNOWN; a current-object absence is not proof of erasure from backups,
soft delete or historical versions. Azure behavior has not been verified against a live account.

## Problem

The document retention operation calls external blob deletion inside a database transaction. If the
process fails after the blob is deleted and before the transaction commits, the bytes may be absent
while the database pointer and audit show no committed deletion. A retry cannot restore the data.
The existing `ExternalOperation` ledger records intent before external effects, but the retention
path does not use it and its blob store has no metadata-only probe contract. Retention execution is
disabled by default. Do not enable it for production on the basis of this proposal.

## Proposed approach

1. Record a tenant-scoped operation for each immutable document version and a fingerprint of its
   target, linked to the case and approved retention rule. Commit the deletion intent and audit
   before any external call. Never store document content or credentials in the ledger.
2. Serialize admission of deletion and legal-hold placement for the case. Before dispatch, check
   the approved rule, current case eligibility and active holds. Define an explicit durable cutoff:
   a hold committed before admission blocks dispatch; a hold committed after admission cannot
   promise restoration of an already dispatched deletion. Make this visible to the operator.
3. Provide a bounded metadata-only storage probe that distinguishes definitely present, definitely
   absent and unknown. A timeout, authorization error, versioning ambiguity, soft delete, or other
   inconclusive provider response must be unknown, not absence. Implement and test each adapter's
   semantics before relying on it.
4. Dispatch deletion with a stable operation key where supported. On interruption, probe before
   retrying; preserve an uncertain state and require authorized human reconciliation if the effect
   cannot be established. Never automatically convert an unknown outcome into a successful purge.
5. In a later transaction record the confirmed outcome and audit, and clear the matching storage
   pointer only if the version still refers to the intended object. Prevent changed objects or a
   different tenant from being reconciled using a stale intent. Track partial completion separately
   from final database cleanup.
6. Define backup, snapshots, soft-delete and object-version lifecycle treatment and evidence of
   deletion separately. A provider's successful delete response does not prove removal from backups.

The existing ledger is a candidate, not an automatic solution: its present `execute_once` flow,
leases, provider semantics and separate transaction boundaries must be assessed against the legal
hold cutoff and tenant authorization before reuse. The current case locks alone do not provide a
durable distributed deletion protocol.

## Required verification before enabling

- Synthetic crash or timeout before the external call, after deletion, and before/after outcome
  commit; verify that committed intent survives, recovery never silently loses an outcome, and the
  final audit and pointer agree with a proven provider result.
- Both orderings of concurrent hold and deletion admission, retry and reconciliation races,
  authorization and cross-tenant denial, stale versions, duplicate requests and worker restarts.
- Local and Azure adapter checks for absent, present and unknown responses, including actual
  versioning/soft-delete configuration. A mock cannot establish Azure production behavior.
- Restore drill with approved retention and legal-hold reconciliation, operational ownership,
  institution-approved periods, and documented risk acceptance where required.

No retention period, data owner, organizational approval, recovery objective or live-provider
behavior is established by this proposal. Until the mechanism is implemented and accepted, retain
the existing disabled-by-default setting and treat interrupted deletion as an operational incident.

# FinAgent independent evaluation — preparation draft

Status: **not executed; independent reviewers and locked validation/release sets are pending**. This is a preparation record, not evidence of model quality or approval.

The existing `aml-synthetic-v1` collection has been used in development and must not be called a holdout. Keep the experimental assistant disabled until its release gates pass. Select the evidence-linked report draft as the candidate capability and preserve deterministic calculations separately from model-generated language.

## Materials to prepare

1. Obtain authorization for data and reviewers. Assemble distinct synthetic English and Arabic scenarios, including missing, stale, conflicting and irrelevant evidence, cross-tenant access denial, and examples where the correct response is to abstain.
2. Assign scenario lineage, evidence snapshots and source references. Agree the source facts, permissible claims and expected abstentions with qualified independent reviewers before exposing the final set to candidate runs. Freeze versioned labels, input hashes and reviewer decisions.
3. Define acceptance thresholds, a scoring rubric and adjudication process with the owners before evaluation. Record disagreements; do not silently replace labels or infer independence from role names.
4. Record each execution's provider and model version, prompt/template version, source snapshot and dataset version, configuration, timestamp, latency, usage, failures and retry policy. Distinguish deterministic fixtures from real model calls.
5. Evaluate claim support, citation accuracy and relevance, contradictions and omissions, abstention, analyst usefulness and permission boundaries for both languages. A matching quotation alone does not establish semantic correctness. Document denominators, confidence and error examples, including unsupported or inaccessible evidence.
6. Keep validation and final release results separate. Any prompt, label or dataset change after inspection invalidates the affected final evaluation; document and rerun under the agreed governance process.

No independent human ratings, real provider execution, approved thresholds or release acceptance are claimed by this draft.

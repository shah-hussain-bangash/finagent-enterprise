# Release candidate — synthetic investigation

This integration branch is under review in [PR #8](https://github.com/shah-hussain-bangash/finagent-enterprise/pull/8); it is not a production release. Use the PR's current head and CI results as the authority for the exact candidate revision. The branch and `main` have diverged and need reconciliation before a merge. The separate [UI preview PR #2](https://github.com/shah-hussain-bangash/finagent-enterprise/pull/2) is a draft and contains illustrative interactions.

## Reproducible starting point

Use a clean checkout of the candidate revision. The [README setup](../../README.md#run-locally) describes the local stack, and the [provisional acceptance journey](../testing/acceptance-journey.md) describes the exercised synthetic workflow. CI and the documented constraints-based Python install use `requirements.lock`; `apps/web/package-lock.json` records the web dependency tree. The constraints file excludes platform-specific `greenlet` and browser tooling; CI pins Playwright separately. This is a constraints file rather than a complete hashed, platform-specific lock. The constrained CI install passed at the revision in run #184 below; later revisions require their own checks. Review migrations and configuration before connecting an existing database; use disposable synthetic data for tests.

## Evidence and limitations

[CI run #217](https://github.com/shah-hussain-bangash/finagent-enterprise/actions/runs/48772255085) passed all seven jobs for revision `7df1c43f1773ffc57122a7381e0574c2479d1627`: 35 synthetic browser tests passed; 345 release-blocker tests passed (532 deselected); 832 full-suite tests passed (45 deselected); the generated evidence recorded zero skips; and all 85 selected security-control mutations were caught. Each test suite reported one warning. Images were built but not published or signed. These results apply to that revision; consult the PR for later changes.

The browser acceptance job in [run #214](https://github.com/shah-hussain-bangash/finagent-enterprise/actions/runs/48766638140) failed intermittently when the Evidence navigation did not complete within the assertion timeout. The same browser suite passed in run #215, and focused local Windows repetitions passed. The cause remains unknown. Revision `7df1c43f1773ffc57122a7381e0574c2479d1627` added a trace on failure for that synthetic test; an intentionally induced failure in an isolated copy verified trace creation. Such traces may contain synthetic session details and are for the synthetic environment only.

[CI run #184](https://github.com/shah-hussain-bangash/finagent-enterprise/actions/runs/48735894027)
passed all seven jobs for revision `f16b3420199786c7e4e99e8e61641e7bab65b099`:
345 release-blocker tests passed (522 deselected), 826 full-suite tests passed
(41 deselected), the evidence gate recorded zero skipped tests, all 85 selected
security-control mutations were caught, and the image builds passed. Synthetic
browser acceptance, web, security, quality and infrastructure checks also passed.
Images were neither published nor signed. This is evidence for that revision;
check the PR for the results of later changes.

[Run #180](https://github.com/shah-hussain-bangash/finagent-enterprise/actions/runs/48733996721)
found vulnerable dependencies when the existing constraints were first applied in CI.
The candidate updated those dependencies without disabling the audit. An intermediate
[run #183](https://github.com/shah-hussain-bangash/finagent-enterprise/actions/runs/48735244504)
then exposed a filelock pin incompatible with Python 3.12; the pin was corrected before
run #184.

[CI run #172](https://github.com/shah-hussain-bangash/finagent-enterprise/actions/runs/48727929963)
passed all seven jobs at `f64a994c0b616b9df3fd96f395d1913297ac4029`: 31 synthetic browser
scenarios, 345 release-blocker tests (512 deselected), 816 full-suite tests (41 deselected),
the no-skips evidence gate, 83/83 selected mutations, and image builds. Images were neither
published nor signed. Later changes, including restore protection, were tested separately in run #184.

[CI run #169](https://github.com/shah-hussain-bangash/finagent-enterprise/actions/runs/48723966373) tested revision `3172e2dd6d5a53cc111f83bfc016829a01d8ca46`: the release-blocker selection passed 345 tests, while the full suite passed 813 with one OCR test skipped and 41 deselected. The no-skips evidence gate therefore failed, and images were skipped. The CI configuration was then updated to install local OCR tools; run #172 subsequently passed its no-skips gate. Browser, web, security, quality and infrastructure jobs passed in run #169. Later source changes require new checks. [Run #168](https://github.com/shah-hussain-bangash/finagent-enterprise/actions/runs/48723564825) exposed missing OpenAPI endpoints after the type and unit checks passed. [Run #167](https://github.com/shah-hussain-bangash/finagent-enterprise/actions/runs/48723158603) exposed Python type-check errors; earlier [run #166](https://github.com/shah-hussain-bangash/finagent-enterprise/actions/runs/48535917418) failed formatting and frontend test loading. Integration and image jobs were skipped in those earlier failed runs.

The finalized local synthetic example used separate analyst, reviewer and supervisor identities. Its two older documents remain quarantined after recorded supervisor reviews; separate parsed synthetic evidence was selected. The report is a historical snapshot, not a regulatory filing, and document authenticity remains unverified. The public Render preview is browser-only, with no live account authentication, saved decisions, connected case data or live AI.

Transaction calculations show posted credits and debits as separate directional
totals. The source contract does not model refund relationships, so no refund netting
is inferred. Negative amounts are included as supplied; when present, the calculation
discloses that their source sign and direction conventions require review. These
deterministic disclosures are retained as report limitations. A source-specific refund
and signed-amount policy still requires an accountable decision.
Calculation rule `aml-calcs-0.4-SYNTHETIC` retains meaningful fractional digits
in monetary outputs rather than rounding every currency to two places. Values
requiring more than 18 fractional places fail instead of being silently formatted;
this technical bound is not a currency minor-unit policy. Monetary addition and
threshold-band calculations fail when the active Decimal precision would discard
significant digits, rather than silently reporting a rounded result. This is a
fail-closed technical bound, not validation for every possible amount. The turnover
ratio is still rounded to two decimal places using half-even rounding; its division
and rounding behavior, Decimal context limits, source currency rules and target-
institution policies require further validation for production use.

The largest posted debit is selected from actual posted values, including negative
source-signed amounts. For signed debits it is the numerically greatest value, not
the largest absolute amount; source sign conventions remain unverified. The legacy
`LARGE_OUTGOING_TRANSFER` indicator identifier is retained for evaluation compatibility,
but its displayed claim and policy query describe a threshold-sized posted debit. The
calculation does not establish the payment channel or its order relative to deposits.

Transaction pagination marks a window incomplete when the source omits or returns
an invalid transaction list or reported total, or changes its reported total or
schema version between pages. This detects those inconsistencies,
but a stable count and schema do not prove the source held a consistent snapshot;
the current connector does not require a stable snapshot token. Live source
contracts and snapshot semantics remain to be verified.

Remaining acceptance includes clean-checkout reproduction, broader financial correctness and recovery checks, independent English/Arabic AI evaluation, accessibility, performance, and live-provider or source-system validation. Synthetic thresholds are local research defaults, not approved bank policy. Historical test results and screenshots apply only to their stated revisions and environments; they do not establish production readiness.

The [identity evidence draft](20-IDENTITY-EVIDENCE-DRAFT.md) distinguishes local checks from
provider acceptance. The [independent evaluation preparation](../testing/independent-evaluation-preparation.md)
describes the unexecuted English/Arabic review process and does not claim model performance.

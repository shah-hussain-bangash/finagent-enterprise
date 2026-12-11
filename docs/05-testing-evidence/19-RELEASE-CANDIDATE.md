# Release candidate — synthetic investigation

This integration branch is under review in [PR #8](https://github.com/shah-hussain-bangash/finagent-enterprise/pull/8); it is not a production release. Use the PR's current head and CI results as the authority for the exact candidate revision. The branch and `main` have diverged and need reconciliation before a merge. The separate [UI preview PR #2](https://github.com/shah-hussain-bangash/finagent-enterprise/pull/2) is a draft and contains illustrative interactions.

## Reproducible starting point

Use a clean checkout of the candidate revision. The [README setup](../../README.md#run-locally) describes the local stack, and the [provisional acceptance journey](../testing/acceptance-journey.md) describes the exercised synthetic workflow. CI and the documented constraints-based Python install use `requirements.lock`; `apps/web/package-lock.json` records the web dependency tree. The constraints file excludes platform-specific `greenlet` and browser tooling; CI pins Playwright separately. This is a constraints file rather than a complete hashed, platform-specific lock, and its revised CI install needs verification on the current candidate. Review migrations and configuration before connecting an existing database; use disposable synthetic data for tests.

## Evidence and limitations

[CI run #172](https://github.com/shah-hussain-bangash/finagent-enterprise/actions/runs/48727929963)
passed all seven jobs at `f64a994c0b616b9df3fd96f395d1913297ac4029`: 31 synthetic browser
scenarios, 345 release-blocker tests (512 deselected), 816 full-suite tests (41 deselected),
the no-skips evidence gate, 83/83 selected mutations, and image builds. Images were neither
published nor signed. Later commits, including restore protection, require their own complete CI.

[CI run #169](https://github.com/shah-hussain-bangash/finagent-enterprise/actions/runs/48723966373) tested revision `3172e2dd6d5a53cc111f83bfc016829a01d8ca46`: the release-blocker selection passed 345 tests, while the full suite passed 813 with one OCR test skipped and 41 deselected. The no-skips evidence gate therefore failed, and images were skipped. The CI configuration was then updated to install local OCR tools; run #172 subsequently passed its no-skips gate. Browser, web, security, quality and infrastructure jobs passed in run #169. Later source changes require new checks. [Run #168](https://github.com/shah-hussain-bangash/finagent-enterprise/actions/runs/48723564825) exposed missing OpenAPI endpoints after the type and unit checks passed. [Run #167](https://github.com/shah-hussain-bangash/finagent-enterprise/actions/runs/48723158603) exposed Python type-check errors; earlier [run #166](https://github.com/shah-hussain-bangash/finagent-enterprise/actions/runs/48535917418) failed formatting and frontend test loading. Integration and image jobs were skipped in those earlier failed runs.

The finalized local synthetic example used separate analyst, reviewer and supervisor identities. Its two older documents remain quarantined after recorded supervisor reviews; separate parsed synthetic evidence was selected. The report is a historical snapshot, not a regulatory filing, and document authenticity remains unverified. The public Render preview is browser-only, with no live account authentication, saved decisions, connected case data or live AI.

Remaining acceptance includes the complete final-head pipeline, clean-checkout reproduction, broader financial correctness and recovery checks, independent English/Arabic AI evaluation, accessibility, performance, and live-provider or source-system validation. Synthetic thresholds are local research defaults, not approved bank policy. Historical test results and screenshots apply only to their stated revisions and environments; they do not establish production readiness.

The [identity evidence draft](20-IDENTITY-EVIDENCE-DRAFT.md) distinguishes local checks from
provider acceptance. The [independent evaluation preparation](../testing/independent-evaluation-preparation.md)
describes the unexecuted English/Arabic review process and does not claim model performance.

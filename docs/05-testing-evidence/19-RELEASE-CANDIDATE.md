# Release candidate — synthetic investigation

This integration branch is under review in [PR #8](https://github.com/shah-hussain-bangash/finagent-enterprise/pull/8); it is not a production release. Use the PR's current head and CI results as the authority for the exact candidate revision. The branch and `main` have diverged and need reconciliation before a merge. The separate [UI preview PR #2](https://github.com/shah-hussain-bangash/finagent-enterprise/pull/2) is a draft and contains illustrative interactions.

## Reproducible starting point

Use a clean checkout of the candidate revision. The [README setup](../../README.md#run-locally) describes the local stack, and the [provisional acceptance journey](../testing/acceptance-journey.md) describes the exercised synthetic workflow. Python dependencies are bounded by `requirements.lock` when the documented constraints-based install is used; `apps/web/package-lock.json` records the web dependency tree. CI currently installs the Python dev extra without that constraints file, so its resolution is not fully pinned. Review migrations and configuration before connecting an existing database; use disposable synthetic data for tests.

## Evidence and limitations

[CI run #169](https://github.com/shah-hussain-bangash/finagent-enterprise/actions/runs/48723966373) tests revision `3172e2dd6d5a53cc111f83bfc016829a01d8ca46`; check its final job results before relying on it. Later source changes require new checks. [Run #168](https://github.com/shah-hussain-bangash/finagent-enterprise/actions/runs/48723564825) exposed missing OpenAPI endpoints after the type and unit checks passed. [Run #167](https://github.com/shah-hussain-bangash/finagent-enterprise/actions/runs/48723158603) exposed Python type-check errors; earlier [run #166](https://github.com/shah-hussain-bangash/finagent-enterprise/actions/runs/48535917418) failed formatting and frontend test loading. Integration and image jobs were skipped in those failed runs.

The finalized local synthetic example used separate analyst, reviewer and supervisor identities. Its two older documents remain quarantined after recorded supervisor reviews; separate parsed synthetic evidence was selected. The report is a historical snapshot, not a regulatory filing, and document authenticity remains unverified. The public Render preview is browser-only, with no live account authentication, saved decisions, connected case data or live AI.

Remaining acceptance includes the complete final-head pipeline, clean-checkout reproduction, broader financial correctness and recovery checks, independent English/Arabic AI evaluation, accessibility, performance, and live-provider or source-system validation. Synthetic thresholds are local research defaults, not approved bank policy. Historical test results and screenshots apply only to their stated revisions and environments; they do not establish production readiness.

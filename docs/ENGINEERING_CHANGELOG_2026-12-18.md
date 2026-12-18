# Engineering changelog — 18 December 2026

## Phase 18 — Dashboard AI usage limits

- Added per-user daily/monthly dashboard request and provider-reported token limits.
- Added warning thresholds and optional blocking when configured limits are reached.
- Kept enforcement scoped to dashboard Playground and Template Studio inference.
- Documented best-effort semantics: concurrent/in-flight requests and missing provider-reported token usage can exceed or undercount a limit.
- Existing implementation commit: `f7fa27880bbf72f8a1c557bfceb52df2be1d78a7`.

## Phase 19 — Provider quota intelligence

- Captured a narrow allow-list of numeric quota and retry headers from provider error responses.
- Persisted safe metadata in the signed-in user's latest request history.
- Added credential-level rate-limit, billing/credit, credential-rejected and approaching-limit signals.
- Avoided quota polling and did not persist arbitrary headers, keys, prompts, responses or account identifiers.
- Existing implementation commit: `d242b43899ee158f105668d52155d9a136928b8a`.

## Phase 20 — Recovery-aware provider health

- Corrected health classification so lifetime failure counters no longer leave a recovered credential permanently degraded.
- Successful requests reset consecutive failures and cooldown while retaining historical failure counts.
- Providers with all credentials in active cooldown are excluded from fallback suggestions; they remain visible in diagnostics.
- Provider-level health now remains usable when at least one saved credential is healthy, while individual cooling credentials remain visible.
- Added regression tests for recovery and mixed healthy/cooling credentials.
- Implementation commit: `460c029e2ccf3deea1e6727c2c7deae432d38bf1`.
- Regression test commit: `df861e4bc184941a260a8194aeb9e30d947e5930`.

## Website and documentation polish

- Replaced the dashboard Usage Insights placeholder with a read-only view backed by the existing authenticated usage analytics endpoint.
- Added monthly totals, daily request visualization, a daily breakdown table, accessible status text and empty/error states.
- Added Usage Insights to the shared dashboard navigation and the dashboard Overview.
- Added a public-only XML sitemap and crawler policy excluding authenticated dashboard routes.
- Extended the static website checker to validate sitemap targets and crawler directives.
- Updated the privacy notice to disclose dashboard-only aggregate usage, 90-day retention, provider-reported tokens and the absence of cost estimates.
- Expanded README dashboard documentation.
- Added [Dashboard Usage Insights](DASHBOARD_USAGE_INSIGHTS.md), [Project Map](PROJECT_MAP.md), and [Live Website Audit](LIVE_WEBSITE_AUDIT_2026-12-18.md).
- The published site still serves the previous Insights placeholder. Repository changes are not a deployment.

## Verification

- GitHub Actions Tests passed on the latest repository commit recorded in this changelog.
- Python unit tests passed.
- Website local-link and asset validation passed.
- Worker typecheck and Worker test harness passed.
- Dashboard JavaScript syntax checks passed.
- A Docker image workflow completed successfully on the preceding source commit; the newest Docker workflow for the latest documentation/privacy update was pending at the time of the audit.
- Vercel status has reported a build-rate-limit failure. This is separate from GitHub Actions test success.
- No Wispbyte deployment was performed.

## Repository hygiene

- The repository currently has 31 non-main branches.
- Branch comparison found 27 branches with commits ahead of main and four already behind main with no unique commits.
- The ahead branches contain a mix of old Bifrost experiments, media/voice changes, Discord UI changes, deployment fixes and documentation. They were not deleted because their unique commits have not been audited for equivalence with current main; deleting them blindly risks losing work.

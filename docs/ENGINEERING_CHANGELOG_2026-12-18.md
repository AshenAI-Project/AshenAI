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


## Phase 21 — Discord Components V2 command cards

- Merged PR #42 (87995b18046af8ca608b1c8be1224f857db70e22): Components V2 cards for /budget, /privacy, /notes, and /serversetup, plus corrected media-provider gallery line breaks.
- Fixed the privacy Cancel action so it replaces the V2 card with another V2 view instead of attempting to write legacy message content (7adfcc25a19ae133ad10bf35563c61948b2c9e85).
- Added regression coverage for the privacy card structure and cancellation callback (68056630e3b5dfcde88044fea547e0451d0ce958).
- Merged PR #41 (32966a28807c80bbab7c32129c12ec7bd2d61fe3): Components V2 cards for /status, /model, and /leaderboard, with provider branding and clearer empty states.
- Corrected escaped newline rendering in model and leaderboard cards.
- Restored the global Discord route's provider/model/cap diagnostics to owner-only visibility. Regular /status remains user-scoped and does not expose shared route limits.
- Updated regression tests to inspect LayoutView/TextDisplay content instead of assuming plain-text positional arguments.
- Added a regression test that verifies non-owners cannot see global route limits.
- Added the Discord Components V2 implementation guide.

## Fresh integration audit

- Re-read the current main tree and rechecked the open Discord UI proposals.
- PR #43 remains unmerged and conflict-marked. Its proposed setup modal currently omits the main-branch free/paid model-policy guard before connection testing and credential saving; its PR description also lists OpenRouter OAuth and owner-only shared-media-default controls as follow-up work. Do not merge until these gaps are addressed and the branch is reconciled with current main.
- The live homepage currently returns HTTP 200 and presents the current BYOK/starter positioning.
- The live /dashboard/insights.html route still serves the old “not available yet” placeholder even though the repository source contains the Usage Insights implementation. This is a hosting/deployment mismatch, not a passing live-page check.
- A read-only Cloudflare inspection confirmed the deployed ashenai Worker and its current resource connections. No manual deployment command was issued during this audit.
- The latest GitHub Actions Tests run on 74248f2be859e8651c2d7f33c7ef28d332e74139 passed Python unit tests, website reference validation, Worker typecheck, Worker test harness and dashboard JavaScript syntax checks.
- The Docker image build for that commit was still in progress at the time of this update.
- No Wispbyte deployment or manual website deployment was performed.


## Phase 22 — Dashboard Usage Insights correctness

- Fixed the success-rate metric so percentages such as 90.0% are rendered as percentages rather than passed through numeric formatting (which produced NaN).
- Preserved numeric formatting for request and token totals.
- Added browser-free Vitest coverage for a populated month and an empty month in tests/dashboard-insights.test.ts.
- The endpoint contract was rechecked against bot/provider_api.py: the dashboard receives currentMonth aggregates and daily rows scoped to the authenticated user, with provider-reported token counts and no cost estimate.

## Phase 23 — Great Sage Voice branding

- Replaced the stale third-party Deepgram icon with the current official Deepgram PNG icon.
- Added the official Deepgram homepage social image as the Great Sage Voice banner asset. The source and exact asset URLs are recorded in docs/provider-model-logo-assets.md.
- Updated the unified Discord setup view to show a Components V2 Section with the Deepgram logo and a MediaGallery with the official brand image.
- Updated /speak response embeds to include the same provider logo and brand image alongside the generated audio attachment.
- Added tests/test_voice_branding.py and updated the existing setup-view regression test to cover the new component tree.
- The latest Tests workflow on current main commit 50a7535a9c08f8a7e1dafd4643680fc36fc8d7a2 (run 50220695771) passed Python unit tests, Worker typecheck/test harness, dashboard JavaScript syntax checks and website validation.
- The Docker image build-and-push workflow for that same latest commit was pending at the time of this update. Earlier Docker build-and-push workflow runs passed on commits 523c1a018954342d2cd049ab5b2a99495b86c293 and 298d3bc05cd3ae2d01a5f4da7d8d07898ace0629.
- No manual website, Worker, or Wispbyte deployment was initiated. The live Usage Insights page still needs a hosting deployment to replace its stale placeholder.


## Phase 24 — Setup policy regression and stale-branch review

- Added a direct regression test around the real SetupModal.on_submit path. In Free mode, a paid-only model is rejected before the provider test request, encryption, or credential database writes; the user receives an ephemeral instruction to opt into Paid mode explicitly.
- Re-audited draft PR #43 (feature/setup-single-card-components-v2) against current main.
- The PR is 10 commits ahead but 390 commits behind current main; its two-file diff is therefore not safe to merge as-is.
- Confirmed its SetupModal implementation does not enforce the current core.ai_policy Free/Paid guard and calls the provider test without the current billing_mode argument. The PR's base commit predates core/ai_policy.py, so copying only the guard would create a broken import. The main branch remains protected by its existing guard.
- Restored ordered provider-priority persistence in the PR branch after finding the redesign had dropped the current main behavior that makes a newly connected provider primary while retaining existing fallbacks.
- The PR remains draft and unmerged. It needs a real rebase/port onto current main, followed by full current-main test coverage, before it can be considered for merge.
- Current main's Tests and Docker workflows had both passed on c9e73c8; the new regression test triggers fresh CI on this follow-up commit.


## Phase 25 — Global Discord route controls audit (open finding)

- Audited the owner-only global route controls and traced the global OpenRouter key selection in bot/chat.py.
- Found that /set_global_request_limit, /set_global_token_limit, and /toggle_free_mode currently ignore their supplied values. The first two only instruct the owner to edit environment variables and restart; the third also does not change the hardcoded free-only setting.
- Found that OPENROUTER_GLOBAL_REQUEST_CAP and OPENROUTER_GLOBAL_TOKEN_CAP are displayed in owner status but are not currently enforced by the request-routing path. OPENROUTER_GLOBAL_CONCURRENT is also not enforced there.
- This is a real functionality and transparency defect. It is intentionally recorded as an open finding rather than pretending that the commands work. The follow-up implementation must add request-source attribution so personal OpenRouter BYOK traffic is never charged against the operator's global route caps, enforce shared-route limits before requests, and keep the operator route permanently free-only.
- No global routing behavior or environment settings were changed in this audit. Existing personal BYOK routing remains unchanged.

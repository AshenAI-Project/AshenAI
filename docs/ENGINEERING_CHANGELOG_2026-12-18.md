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


## Phase 25 — Global Discord route controls enforcement

- Implemented persistent owner-adjustable daily request and provider-reported token caps in `core/global_route.py`, stored in SQLite `meta` so changes take effect immediately and survive restarts. Both limits are validated to 1–10,000,000.
- Added an atomic SQLite request reservation before every operator-global inference. Failed attempts consume a request reservation; the request cap cannot be raced by simultaneous requests.
- Enforced the token budget with an atomic per-request reservation before inference. Input tokens are conservatively estimated, output is capped at 2,048 tokens or the remaining allowance (whichever is lower), and provider-reported usage settles the reservation. If upstream usage is unavailable after output or completion, the reservation estimate remains charged; failures before any output charge only the estimated input. Tokenizer-estimation variance can still cause a small overrun, but concurrent requests cannot all bypass the same unreserved budget.
- Added a dedicated shared-route concurrency semaphore. Personal BYOK traffic does not reserve the shared request/token budget or concurrency slots.
- Added explicit request-source metadata for personal OpenRouter OAuth/BYOK, other personal BYOK, server-owner BYOK, starter, and operator-global free routes. Usage is no longer inferred from the model name, so a personal OpenRouter key using `openrouter/free` is not miscounted as operator-global usage.
- Applied the shared-route guard to normal chat, character/simple replies, the last-resort global fallback, `/compare`, and code-helper completions through the same gateway route chain. Dashboard inference remains on user-owned credentials and is not routed through the operator-global key.
- Replaced the no-op `/set_global_request_limit` and `/set_global_token_limit` responses with persisted updates. `/global_status` and owner-only `/status` now show request usage, token budget used/reserved, provider-reported tokens, estimated/charged tokens and outstanding reservations. `/toggle_free_mode` explicitly refuses to disable the permanently free-only operator route.
- Added `tests/test_global_route.py` for concurrent request/token reservations, output ceilings, settlement, persisted settings, gateway enforcement, and personal OpenRouter BYOK isolation. CI passed on commit `c6fa27c085ae06ab251ce3079c1bf9a6f5fd7c8a` (627 Python tests plus TypeScript tests). The Docker build-and-push workflow for that commit was queued at the time of this update.
- Updated the public command reference to describe the real owner controls. No deployment was performed.

## Phase 26 — Repository and draft-PR disposition

- Rechecked the GitHub repository after the global-route work. `main` remains the active source of truth; 31 non-main branches remain present.
- The prior branch-diff audit recorded 27 branches with commits ahead of main and four branches already behind main. No branches were deleted in this pass: the ahead branches contain distinct Bifrost, media/voice, UI, deployment and documentation work that has not been proven equivalent to current main.
- Rechecked the only open pull request, #43 (`feature/setup-single-card-components-v2`). It remains draft and GitHub reports it as not mergeable; it contains 12 commits and changes only `bot/commands.py` and `tests/test_help_status.py`. Its setup implementation still needs a current-main port/rebase and the existing Free/Paid guard, provider-order persistence and OAuth/shared-media behavior must be retained.
- No branch deletion, PR merge, Wispbyte deployment or manual website deployment was performed.
- CI and Docker image build-and-push both passed on commit `f6ddcb44c056e0d50a63397226436d59d903d969`; the next documentation commit triggers its own validation run.


## Phase 27 — Discord multi-key setup and rotation

- Changed Discord `/setup` to add a new encrypted credential through `core.credentials.add_key` instead of overwriting the provider's legacy key row. Existing credentials remain available as fallbacks.
- Added preflight duplicate-key and five-keys-per-provider checks before the provider connection test, avoiding unnecessary test requests for duplicates or full credential sets.
- New managed credentials receive a priority above the existing primary, so a successfully connected replacement becomes the first key attempted while previous keys remain backups.
- Added the private `/keys` command with owner-scoped ephemeral controls to list credential metadata (never secret material), select a saved key, promote a managed key to primary, remove a retired key, and open setup to add another key.
- Added primary-key selection in `core.credentials`; removal clears the selected provider only when no saved credentials remain and cleans up the legacy OpenRouter OAuth marker when applicable.
- Added regression coverage for primary ordering, managed-key setup, owner-only controls, duplicate rejection before provider testing, and the guarantee that saved key material never appears in the UI. CI passed on commit `01a74ed64b3b2729f214d79ab0ddd188d0dd8ae8` (634 Python tests plus TypeScript tests); Docker build-and-push also passed on that commit.
- Updated README, public command documentation, project map and task plan. No deployment was performed.


## Phase 28 — Media credential routing and shared quota regression coverage

- Added command-level regression tests for image and Great Sage voice routing: personal keys bypass the operator shared secret and shared daily-use counter; shared keys are used only when no personal key is configured.
- Verified that corrupt personal credentials and provider authentication failures fail closed rather than silently falling back to shared credentials.
- Verified that shared image and voice operations reserve the per-user daily allowance, quota exhaustion prevents generation, and failed shared image generation refunds its reserved use.
- Verified that `/mediareset` removes the personal media key and clears the personal provider/model selection so shared defaults can be used again.
- Existing media key-rotation coverage continues to verify retrying a second saved personal credential after retryable upstream failures.
- Added `tests/test_media_routing_policy.py`. CI passed on commit `0a183fdecbb795a7329ec98b2324f5b465f11517` (643 Python tests plus TypeScript tests); the Docker build-and-push workflow also passed on that commit.
- Live provider delivery, real Discord attachment acceptance and restart persistence remain unverified and are still pending. No deployment was performed.


## Phase 29 — Dashboard write protection and Discord OAuth refresh safety

- Added direct regression tests for the CSRF gates used by dashboard provider writes, private-template writes and guild-settings writes. Missing and incorrect CSRF headers are rejected; a matching per-session token is accepted.
- Audited template owner moderation actions: both submission review and report review route through the owner-session helper, which requires the same CSRF token before mutation. Guild mutations authorize the current Discord Manage Server permission and bot membership before checking CSRF.
- Hardened Discord OAuth refresh against concurrent requests. A process-wide async lock serializes refresh-token rotation; each waiter re-reads the latest encrypted session row after acquiring the lock, so a second request reuses the newly refreshed access token instead of racing the old rotating refresh token.
- The refreshed access and refresh tokens remain encrypted at rest, and a deleted/expired session is rejected before refresh.
- Added tests for concurrent refresh single-flight and expired/deleted sessions. Tests workflow passed on commit `31dc14d64d1960c2613e59a526ae6d10709ad376` (unit tests and TypeScript tests).
- Docker build-and-push for that exact commit was still in progress at the time of this changelog update. No deployment was performed.

## Phase 30 — OpenRouter OAuth protocol test modernization

- Replaced the old `tests/test_oauth_protocol.py` placeholder suite, whose assertions were mostly unconditional `assertTrue(True)`, with executable tests against the current `bot.openrouter_oauth` implementation.
- Coverage now verifies internal Bearer authentication, strict Discord user-ID parsing, HTTPS callback enforcement, safe callback-page escaping/security headers, user-bound hashed OAuth state, PKCE S256 parameters, one-time state consumption, replay rejection, and encrypted key persistence.
- The tests verify the OpenRouter API key is encrypted with the correct user/provider scope and is not present in the persistence payload as plaintext.
- CI passed on commit `2c40a57e1facdbbebb895707f646a8508a520ce6` (unit tests and TypeScript tests). Docker build-and-push for that exact commit was still in progress at the time of this update.
- No Worker secrets were configured or changed, and no production deployment was performed. The live OAuth cycle remains a release gate.

## Phase 31 — Bundled website staging and live public verification

- Added regression tests for the local website staging runtime: public-file allowlisting, fingerprint refresh, preservation of the last-known-good site when source files are missing, and exclusion of private root files.
- Tightened the staging allowlist so nested public directories serve only known web asset extensions (HTML, CSS, JS, SVG, XML, text and common image/font formats). Markdown, Python source and archives inside public directories are no longer copied into the served site.
- Rechecked the live production origin with uncached requests. `/healthz`, `/readyz`, `/api/v1`, `/status.html`, `/dashboard/insights.html`, `/dashboard/providers.html`, `/robots.txt` and `/sitemap.xml` all returned HTTP 200. Health reported bot and gateway ready; the status page displayed all monitored services operational.
- Confirmed the old `ashenai-website` Pages repository is not the production source of truth: current backend deployment documentation explicitly identifies `AshenAI/website/` as the bundled source and the legacy Pages project as reference-only. No stale Pages repository sync or Pages deployment was performed.
- Tests passed on commit `11b0cf92ca24aa98fee96cade91048563f3fecdf` (637 Python tests plus TypeScript tests). Docker build-and-push also passed on that exact commit.
- Public checks do not validate signed-in Discord OAuth, provider key mutations, guild changes, image/TTS generation or restart persistence. No Wispbyte restart or production deployment was performed.

## Phase 32 — OAuth gateway routing and legacy Cloudflare inventory

- Fixed a same-host dashboard OAuth routing hazard. `main.py` sets the authoritative `OPENROUTER_OAUTH_GATEWAY_URL`, but the dashboard start handler previously reconstructed the port with `PORT` taking precedence over `API_PORT`. It now uses the configured loopback URL, validates that it targets localhost/127.0.0.1 only, and falls back to `API_PORT` before `PORT`.
- Added regression tests for explicit gateway URL precedence, platform/API port conflicts, and rejection of non-loopback URLs so the internal Bearer secret cannot be forwarded to an arbitrary host.
- Read-only Cloudflare inventory found `ashenai` and `ashenai-oauth-gateway` Worker bindings with the expected secret *names* and shared D1/KV bindings. Secret values are not readable through this API, so their value pairing with Wispbyte secrets was not verified.
- Read-only D1 inspection confirmed the legacy `ashenai-oauth-credentials` database contains the `users`, `user_keys` and `oauth_tickets` tables, expected columns, and the OAuth expiry index. No D1 writes were made.
- Confirmed the active dashboard OAuth start handler calls the local `127.0.0.1` gateway in the same AshenAI process. The Cloudflare OAuth Workers and D1 database are retained legacy infrastructure, not dependencies of the current same-host route; their secret-pairing checks are therefore not current production release gates.
- Tests passed on commit `4aafa3df5f1d0bf864800c95545da880b04520ac` (640 Python tests plus TypeScript tests). Docker build-and-push passed on the same commit.
- The live OAuth end-to-end cycle still needs an owner-controlled test account. No Worker changes, D1 writes, Wispbyte restart, or deployment were performed.

## Phase 33 — Shared Discord route concurrency regression

- Added a gateway-level concurrency test that runs eight simulated operator-global free-route requests through a semaphore configured for two active requests.
- The test verifies that upstream calls never exceed the configured concurrency ceiling and that every successful reservation is settled after the stream completes.
- Strengthened server-scoped routing coverage to assert that an explicitly enabled server global-free fallback is attributed as `global_free`, preserving the operator budget boundary.
- The existing atomic daily request/token reservation, personal OpenRouter BYOK exclusion, output ceiling, usage settlement and cap rejection tests remain in place.
- CI validation is pending for the latest test commits. No provider calls or production changes were made.

## Phase 34 — OpenRouter internal credential endpoint hardening

- Restricted the bot-to-local OpenRouter credential endpoint to its intended `GET` (retrieve) and `DELETE` (disconnect) methods. Unsupported methods now receive HTTP 405 instead of falling through to credential retrieval.
- Added endpoint tests proving retrieval is scoped to the requested Discord user, deletion removes that user's OpenRouter credentials and clears the active provider selection and OAuth sessions, and unsupported methods are rejected.
- Tests workflow passed on commit `846a799ef3cb6df13ccd905400f11f27b64416e7`. Docker build-and-push was queued at the time of this update.
- Live OAuth start/callback/key retrieval/chat/disconnect still requires an owner-controlled test account; no live credentials were requested or used. No deployment was performed.

## Phase 35 — UTC-safe media allowance refunds

- Changed shared image/voice reservations to retain the UTC date on which the allowance was consumed.
- Refunds now update that original date instead of recomputing the current date. This prevents a request that crosses midnight UTC and then fails from incorrectly decrementing the user's new-day allowance.
- Added regression coverage for passing the original reservation date through the image failure path and for the exact SQL refund scope.
- Tests workflow passed on commit `279b3c9d8959e57c1f629d1d97bc30165fc0afcb`: 651 Python tests plus TypeScript tests. The Docker workflow for that exact commit was superseded by later commits before completion.
- No live provider calls or deployments were performed.

## Phase 21 — Media gateway error delivery

- Fixed `/imagine` and `/speak` to catch safe `GatewayError` failures from the media gateway and return the provider-safe user message ephemerally instead of falling through to the generic global slash-command error response.
- Preserved shared media quota refunds when a gateway-level failure occurs.
- Added regression tests for image and Great Sage voice gateway failures, safe user-visible responses, and quota refunds.
- Disabled Discord mention parsing in echoed `/imagine` prompts so user-supplied `@everyone`, role and user mentions cannot trigger notifications.


## Phase 36 — Full repository roadmap and privacy lifecycle hardening

- Added the end-to-end implementation roadmap covering Discord, provider policy, media, dashboard/OAuth, website, security, operations, documentation, CI and live acceptance.
- Expanded privacy deletion to anonymize user-owned templates and shared characters rather than leaving marketplace references orphaned. Community reviews, favorites, reports and installation history remain attached to anonymized tombstones where appropriate.
- Clear stale guild AI-owner references when the user deletes their account, while preserving unrelated guild configuration.
- Added an in-memory SQLite integration test that exercises the actual schema and verifies deleted credentials, sessions, OAuth state, media/route usage, guild routing references, marketplace content and retained community records.
- Removed duplicate arena cleanup statements.

## Phase 37 — Media credential reset and discovery UX

- The mediareset command now removes both legacy user-key rows and managed provider-credential rows. The result message counts both stores, including a managed-only shared key.
- Corrected the media reset command description and added regression tests for personal and owner-managed shared credential removal.
- Renamed the setup discovery action to "View discovered providers" because it displays the periodically refreshed snapshot rather than performing a synchronous upstream scan.
- Escaped upstream provider/billing metadata before displaying it in Discord and guarded malformed discovery summary values.

## Phase 38 — Dashboard sign-in and public disclosure polish

- Split public provider discovery metadata from personalized dashboard model selection. Signed-out visitors can see public discovery information while personalized selectable models, favorites and recent selections remain behind Discord OAuth.
- Replaced misleading signed-out provider-discovery and backup-key errors with explicit Discord sign-in guidance.
- Updated public command, privacy, terms and status copy for personal/shared media credential reset, dashboard sessions, marketplace data deletion/anonymization and the fact that image/TTS delivery is not probed by the status page.
- Added public-copy regression tests for these disclosures.

**Validation note:** The 671-test and Docker/Worker green checkpoint was on an earlier PR #46 head. These subsequent changes require fresh exact-head CI; do not use the earlier checkpoint as release evidence for the newest source.


## Phase 39 — Provider billing truth, media naming and SEO privacy

- Rechecked current official Cloudflare Workers AI, Deepgram Flux TTS, Google Gemini, Groq, Cerebras, Mistral, OpenRouter and Zhipu documentation with Firecrawl.
- Added a source-linked provider billing verification document. Corrected Cerebras trial-credit, Mistral no-API-Free-tier, Zhipu CogView billing, Cloudflare neuron allocation, Deepgram Flux Cliff voice/pricing and OpenRouter account-specific free request-limit disclosures.
- Removed unsupported "Zhipu explicitly free" wording from the media implementation and errors.
- Renamed internal media model/credential symbols so paid/trial media providers are not represented as universally Free.
- Removed the unused legacy Cloudflare Aura/Zeus voice helper; the only active voice engine remains Deepgram Flux Cliff.
- Added noindex/nofollow to all dashboard HTML pages and changed robots.txt so crawlers can read those noindex directives while private API/auth/health endpoints remain disallowed.
- Improved homepage metadata and WebSite JSON-LD; removed blanket "Free API key" guide metadata; refreshed provider-specific guide billing disclosures.
- Added automated SEO contracts for dashboard privacy, sitemap, robots, structured data and provider billing copy.

**Validation note:** All Phase 39 source changes are in the open PR branch. They require fresh exact-head CI and must not be treated as live until an approved Wispbyte release.


## Phase 40 — Provider image URL SSRF hardening

- Validated provider-returned image URLs before fetching: HTTPS only, no userinfo or nonstandard ports, strict vendor-domain boundary for Zhipu, public DNS destinations only, and rejection of private/loopback/link-local/reserved addresses.
- Disabled automatic redirects and added bounded, manually revalidated redirect handling so a provider cannot redirect an image download to an internal address.
- Applied the same public-HTTPS validation to AI Horde worker image URLs.
- Added regression tests for malformed URLs, lookalike vendor domains, private IPs, DNS rebinding indicators, redirect revalidation and private redirect targets.

**Validation note:** The new URL-safety tests and current exact-head CI must pass before this hardening is considered complete.


### Phase 39 correction — Zhipu official docs rechecked

A second search against the current docs.bigmodel.cn documentation (rather than the older open.bigmodel.cn pricing route) confirms that CogView-3-Flash is listed as a free image model. The current image API enum includes cogview-3-flash and returns data[0].url with a 30-day temporary URL. The media adapter and provider catalog now accurately identify it as a documented free model while retaining account eligibility/quota caveats. The source-linked billing verification document uses the current docs.bigmodel.cn URLs.

## Phase 25 — Searchable automatic provider discovery

- /setup now searches the periodic discovery snapshot by provider name, description and model ID.
- Search results with a native adapter open the existing supported provider setup flow.
- Discovered providers without a native adapter are shown as research-only, with unverified billing labels and no connect/routing action.
- Upstream names, model IDs and billing labels are escaped before rendering; malformed records are skipped.
- Added regression tests for native-adapter discovery and pending-provider search.
- Corrected the Mistral guide: Free mode includes no API usage; connect only with an API-enabled plan or prepaid pay-as-you-go, use explicit Paid mode, and check spending limits.
- The earlier discovery/Mistral revision ran 697 Python tests but failed one new guide-copy assertion because HTML line wrapping was not normalized. The assertion was corrected; subsequent provider-search UI changes are undergoing fresh exact-head CI. Do not treat queued checks as passed.
- No merge, deployment or production restart was performed.

## Phase 26 — Billing-aware setup model pickers

- Unified Components V2 setup, the legacy provider picker and OpenRouter's pasted-key flow now share one billing-aware model catalog helper.
- Free mode shows only explicitly verified Free allow-list models; a provider with no verified Free model shows a clear Paid-mode opt-in explanation instead of a misleading custom-model picker.
- Paid mode exposes the provider's curated and discovered model catalog. Custom model entry remains subject to the server-side billing guard.
- Model search now explains when no verified Free model matches instead of implying a custom paid model can be used in Free mode.
- Added regression coverage for Free/Paid picker visibility. Exact-head CI is pending for the latest update.
## Phase 26 — privacy deletion: installation snapshot scrubbing

- Marketplace templates owned by a deleting user are converted to private, non-browsable tombstones so public discovery does not fill with removed-template cards.
- Guild installation rollback snapshots are now replaced with the neutral tombstone payload as well. Previously, merely anonymizing the installer and tombstoning the template record left the original template JSON recoverable from `template_installations.snapshot_json`.
- The lifecycle regression test now asserts that the original private template content is absent from both the template row and installation snapshot.
- This is source-level remediation only; it has not been run against production data. No production DB mutation or migration was performed.
## Phase 27 — reliable privacy deletion interaction

- The `/deletedata` confirmation now defers its Discord component response before running OAuth revocation and multi-table cleanup, then edits the original ephemeral confirmation. This prevents the interaction token from expiring during a longer deletion operation.
- No deletion behavior, production data, or database schema was changed by this UX fix.
## Phase 28 — transparent marketplace deletion disclosure

- Updated the public privacy notice to explain that deleted templates are removed from public marketplace listings, guild rollback snapshots are scrubbed, and other users' community records may remain anonymized to avoid orphaned references.
- Added a copy regression test for the new deletion disclosure.
## Phase 29 — signed-out provider discovery root cause

- Live Firecrawl inspection of the deployed `website/dashboard/providers.js` confirmed the Providers page requested the public discovery catalog and two OAuth-protected personalization endpoints in one `Promise.all`.
- When signed out, the expected 401 from personalization rejected the entire batch and incorrectly displayed a provider-discovery outage, even though the public catalog API returned HTTP 200.
- PR #46 splits public catalog loading from personalized models/favorites and treats the 401 as a sign-in notice. This is a verified source fix, not yet live.
## Phase 30 — deletion confirmation regression coverage

- Added a direct callback test proving `/deletedata` defers the Discord component response before invoking the multi-table cleanup, then edits the original ephemeral response.
- This complements the in-memory SQLite lifecycle test for deleted marketplace content and installation snapshot scrubbing.
## Phase 31 — automated discovery PR validation

- Fixed a GitHub Actions event gap: provider-intelligence PRs are created with `GITHUB_TOKEN`, so GitHub does not automatically start `pull_request` workflows for those bot-created PRs.
- The refresh workflow now explicitly dispatches the safe `tests.yml` workflow against the exact generated branch after opening its PR.
- It deliberately does not dispatch `docker.yml`, because that workflow's manual dispatch path publishes the image. Automated metadata refreshes must never publish a release artifact.
## Phase 32 — repository security maintenance automation

- Added weekly grouped Dependabot updates for Python packages, npm packages and GitHub Actions.
- Added scheduled CodeQL security analysis for Python and JavaScript/TypeScript using the current CodeQL Action v4 major, with the security-extended query suite.
- CodeQL is configured for main pushes, pull requests, weekly scheduled scans and manual dispatch. The first run must complete before claiming findings are clean.
- Daybreak Security access is unavailable in this workspace (`access=denied`); CodeQL and Dependabot provide repository-native continuous coverage but do not replace a broader manual threat-model review.
## Phase 33 — atomic privacy deletion

- Reworked `/deletedata` local cleanup into one SQLite `BEGIN IMMEDIATE` transaction. A missing column/table or storage failure now rolls back all local deletion statements instead of leaving a partially erased account.
- Template child records, tombstones and installation rollback snapshots are handled with subqueries inside the same transaction, avoiding an owner-template lookup race.
- The Discord confirmation now catches transaction failure and reports that local cleanup did not complete. OpenRouter OAuth/PKCE values are local database records; this action removes the local copies but does not revoke provider-side keys or accounts.
- Added a real SQLite rollback regression test and updated lifecycle tests to inspect the transaction batch.
## Phase 35 — CodeQL high-severity OAuth initiation finding

- The first CodeQL run identified a high-severity user-controlled security-check bypass in the Providers dashboard: a URL query parameter could automatically start OpenRouter OAuth after Discord sign-in.
- Removed URL/session-storage-driven automatic authorization. The query parameter may preselect OpenRouter, and a prior sign-in intent now displays a prompt, but starting provider authorization requires an explicit click on the Authorize button.
- Added a regression test asserting that URL-driven auto-start is absent and the explicit click handler remains wired.
- The initial CodeQL check correctly failed on the finding. A new exact-head scan is required to verify the remediation; do not mark the alert fixed until that scan is complete.
## Phase 36 — CodeQL OAuth remediation verified

- Fresh CodeQL v4 analysis completed successfully after the explicit-click fix and reported no new alerts in code changed by PR #46.
- The first run's high-severity alert is no longer reported as a new finding on the corrected head. This does not establish that the default branch has zero pre-existing alerts.
- At the verified code-bearing head: 704 Python tests, TypeScript checks and the single-host Docker PR build passed. The Cloudflare Worker PR preview build also passed; no production Worker deployment occurred.
## Phase 37 — least-privilege provider automation dispatch

- Tightened scheduled provider-intelligence automation after reviewing the dispatch permission requirement: it now uses repository_dispatch, which relies on its existing contents:write permission, instead of granting actions:write.
- The Tests workflow accepts only the provider-intelligence-validation dispatch type and checks out the exact branch carried in the event payload in both Python and TypeScript jobs.
- Docker publishing remains outside this automation path.

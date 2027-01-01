# AshenAI — complete end-to-end delivery checklist

**Updated:** 30 December 2026  
**Canonical repository:** AshenAI-Project/AshenAI (supplied `resheeruu/AshenAI` URL redirects here)  
**Production host:** Wispbyte only  
**Latest verified `main` commit:** `f2517b55a8afc7b90f36869416c8ba87eb7de3d4`. Main Tests, Docker and CodeQL passed on this exact SHA.  
**Live public catalog:** 83 flattened actions; standalone `/reset` and `/compare` are missing. Wispbyte AI Pass is inactive, so deployed commit and deployment history are unverified.

This is the current source of truth. Dated audit reports and old roadmap snapshots are historical, not current acceptance evidence.

## Product boundaries

- One Wispbyte Python process serves the Discord bot, public website, dashboard API, Discord OAuth and OpenRouter OAuth.
- AI inference uses AshenAI's native in-process gateway and native provider adapters. No Bifrost, Render gateway, local model runtime, second API host or required Cloudflare relay.
- No local models and no video generation. Image generation and one fixed Great Sage TTS identity are in scope.
- Provider discovery is informational. Free / Conditional Free / Paid / Unverified tags do not prove account-specific billing, availability or free quota.
- Discord personal requests use the user's authorized credentials. The operator's shared OpenRouter route is Discord-only. Dashboard AI must never fall back to the operator's global key.
- Paid/unknown automatic failover is off by default and requires the user's separate opt-in plus exact model/provider consent.
- Shared media quota target: 10 image and 10 Great Sage voice generations per user per UTC day, with aggregate operator safety ceilings. Personal media keys use the provider account's own quota and do not consume shared counters.

## Completed and merged engineering work

- [x] PR #156 — paid auto-failover consent, exact provider/model consent guard, configurable output-token cap and daily/monthly token preflight safeguards. Merge: 1aea4cb.
- [x] PR #157 — atomic per-user daily request and daily/monthly token reservations for streamed chat, character replies and both sides of /compare; usage settlement and reservation release occur in one SQLite transaction. Merge: ddc8569.
- [x] PR #158 — serialize each user's dashboard usage check, inference and usage persistence in the single-process Wispbyte runtime; unrelated users remain concurrent. Merge: 07d5f75.
- [x] PR #159 — forward output-token caps through Anthropic and dashboard inference; estimate missing successful dashboard token usage and distinguish estimates from provider-reported usage. Merge: 42902e8.
- [x] PR #160 — replace the dashboard privacy placeholder with a privacy center, public policy links and accurate descriptions of Discord privacy controls. The page explicitly states that /export exports only the current channel and that shortening retention immediately purges older messages. Merge: 0163704.
- [x] PR #161 — update Usage Insights to show provider-reported and estimated usage request counts separately and accurately label combined token totals. Merge: 2cc7eb7.
- [x] PR #162 — make the seven-column Usage Insights table readable on small screens and correct the loading-row colspan. Merge: 349f10d.
- [x] PR #163 — remove obsolete Bifrost Docker ignore entries and the stale BIFROST_URL test fixture. Merge: a8784af.
- [x] PR #164 — refresh the current completion plan, implementation roadmap, historical review labeling and Wispbyte snapshot/recovery guidance. Merge: 149ed07.
- [x] PR #166 — remove retired `/aimode` global Free/Paid instructions from the Gemini guide and align regression tests with per-model consent. Merge: 3142051.
- [x] Apache-2.0 license file and package metadata exist for repository code.
- [x] Provider-intelligence refresh includes awesome-free-llm-apis and the structured MIT-licensed freellm-apis directory. FreeLLMAPI remains reference-only because its live catalog is a signed-feed product; imported claims remain unverified and non-routable.
- [x] The active provider registry contains 21 adapters with a model-catalog contract matrix and curated fallbacks where live catalogs are not verified.
- [x] Dashboard provider-key handling is user-scoped and encrypted at rest.
- [x] Setup displays whether provider/voice/image connections are configured, not configured or need attention.
- [x] Shared media quota reservations and refunds have unit regression coverage.
- [x] Wispbyte environment inventory has no Bifrost variables; the old /bifrost server directory was empty. The active runtime uses the native gateway.

## CI and repository state

- [x] PRs #156 through #166 were merged; main application release 3142051 passed Python/TypeScript tests, Docker image build and CodeQL.
- [x] PR #179 removed model search from Discord setup; PR #180 unified settings entry; follow-up command UX fix makes `/settings panel` the single provider setup and connection-management hub; the standalone `/media` center and `/setup` entry point were retired; PR #182 added moderation/server centers; PR #183 added personalization center and persisted response preferences; PR #184 added media center; PR #185 added the live command registry; PR #186 added visible provider-failover notices.
- [x] PR #187 added private Great Sage speed controls, optional Imagine art direction and repaired chat system-prompt composition; exact-head Tests, Docker build and CodeQL passed. Merge: `be0c593`.
- [x] PR #188 refreshed the authoritative delivery checklist and roadmap with verified deployment, health and command-registry evidence. Merge: `acc13b6`.
- [x] PR #190 made Great Sage preference reads/writes resilient, validates saved speed choices and returns private errors on failed writes; this setting is now exposed as `/settings voice` rather than a standalone command. Merge: `aaaf245`.
- [x] PR #192 unified provider and media connection management under `/settings panel`, retired the standalone `/setup` and `/media` entry points, and made saved-connection model changes reuse existing credentials. Merge: `162e10c`.
- [x] PR #193 — removed the duplicate `/trivia` command; `/quiz` remains the canonical quiz entry point. Merge: `12007eb`.
- [x] PR #194 — moved guided server setup into the private `/server` center, retired `/serversetup`, expanded wiring tests to load every production cog, and corrected help/website/README references. Exact-head Python/unit tests, TypeScript tests, Docker build and CodeQL passed. Merge: `ee34234`.
- [x] PR #195 — refreshed the authoritative roadmap, command-count documentation, credential lifecycle guide and dashboard privacy copy. Exact-head CI passed. Merge: `588223e`.
- [x] PR #196 — consolidated personal notes and recurring reminders into `/memory`, preserved the reminder scheduler, added private modals and daily expired-note cleanup, and removed four standalone command entries. Exact-head Python/unit tests, TypeScript tests, Docker build and CodeQL passed. Merge: `713a7c2`.
- [x] PR #197 — grouped moderation actions under `/mod`, preserved the private panel and existing authorization/audit behavior. Exact-head Python/unit tests, TypeScript tests, Docker build and CodeQL passed. Merge: `b4dcce7`.
- [x] PR #198 — grouped server configuration under `/server`, nested lore/persona/QOTD, retained guided setup and permission checks. Exact-head Python/unit tests, TypeScript tests, Docker build and CodeQL passed. Merge: `8b05a80`.
- [x] PR #199 — grouped provider, key, model, consent, budget, retention, personality, profiles, reply style, language, starter and mode actions under `/settings`; the private hub is `/settings panel`. Exact-head Python/unit tests, TypeScript tests, Docker build and CodeQL passed. Merge: `723373e`.
- [x] PR #201 — synchronized README, portal and public command references with the nested `/settings`, `/server` and `/mod` command architecture; corrected the latest deployment snapshot. Exact-head unit tests, TypeScript tests, Docker build and CodeQL passed. Merge: `7bdf7c0`.
- [x] Exact-head Python/TypeScript tests, Docker image build and CodeQL passed for PRs #157–#163 and #166.
- [x] PR #173 merged as `c9978e7`; PR #174 merged as `40943d9`; PR #175 merged as `5557c00`.
- [x] PR-head tests, Python/TypeScript analysis, Docker builds and CodeQL passed for PRs #173, #174 and #175.
- [x] Main-branch Tests, Docker build and CodeQL all passed for merge commit `be0c593`.
- [x] Main-branch Tests, Docker build and CodeQL all passed for docs merge `acc13b6`.
- [x] Main-branch unit tests, TypeScript tests, Docker build and CodeQL for merge `162e10c` passed.
- [x] PR #193 exact-head CI passed; merge `12007eb`.
- [x] PR #194 exact-head Python/unit tests, TypeScript tests, Docker build and CodeQL passed; merge `ee34234`.
- [x] PR #195 exact-head Python/unit tests, TypeScript tests, Docker build and CodeQL passed; merge `588223e`.
- [x] PR #196 exact-head Python/unit tests, TypeScript tests, Docker build and CodeQL passed; merge `713a7c2`.
- [x] PR #197 exact-head Python/unit tests, TypeScript tests, Docker build and CodeQL passed; merge `b4dcce7`.
- [x] PR #198 exact-head Python/unit tests, TypeScript tests, Docker build and CodeQL passed; merge `8b05a80`.
- [x] PR #199 exact-head Python/unit tests, TypeScript tests, Docker build and CodeQL passed; merge `723373e`.
- [x] Superseded the stale documentation-only PR #178 with a refreshed deployment-status PR.
- [x] Saved and verified ACTIVE `Protect main branch` ruleset targeting the default branch. It requires PRs, conversation resolution, `unit-tests`, `typescript-tests`, `build-and-push`, and `Analyze Python and TypeScript`; blocks force pushes and deletion; has zero required approvals and an empty bypass list. Strict up-to-date required status checks are ON (`strict_required_status_checks_policy=true`); bypass list is empty and the current connection cannot bypass.
- [ ] Verify CodeRabbit, SonarQube Cloud, GitGuardian, Snyk, Imgbot and All Contributors are enabled for this repository and actively running. Config files alone are not evidence of active scans.
- [ ] CodeRabbit automatic review is disabled for this repository because it has fewer than 10 stars. Manual review is possible but currently rate-limited; CodeRabbit Verify also reports that a billing admin must review Agent access. Do not claim automatic review is operational.

## Production deployment and runtime

- [x] Wispbyte GitHub deployment follows AshenAI-Project/AshenAI, branch main, repository root, with pip install -r requirements.txt and restart.
- [x] Last successful Wispbyte AI Pass check reported active with expiry `2026-12-27T06:01:17Z`; a subsequent check confirmed it is expired. Wispbyte management tools reject requests until the owner renews through AI Connections.
- [x] PR #199 auto-deploy is confirmed indirectly by the live public API reflecting its command tree; the Wispbyte AI Pass is expired, so direct deployment-console/log verification is unavailable.
- [ ] Renew Wispbyte AI Pass to inspect Wispbyte deployment history, startup logs, Discord sync and server resource state.
- [x] Verified Wispbyte deployment for `162e10c` completed successfully before PR #193 and #194.
- [x] Public production after PR #199: `/healthz` returns `ok`, `/readyz` returns `ready`, and `/api/v1/commands` reports 84 flattened actions across 8 categories.
- [x] Counted 38 top-level application-command entries in production (36 slash roots plus the `Summarize` and `Translate` message context menus).
- [ ] After PR #203, verify `/charmod` is absent and `/character moderation` is live; expected count is 37 top-level entries (35 slash roots plus 2 message context menus).
- [ ] Recheck Wispbyte deployment details and startup console for the 114 application emoji count after AI Pass renewal.
- [x] After deployment a60b05dc (3142051), the homepage rendered, /healthz returned status=ok, /readyz returned status=ready, and both reported bot_ready=true and gateway_ready=true.
- [x] Public smoke check on 26 December 2026: homepage and dashboard shell loaded; `/healthz` reported `status=ok`, bot/gateway ready, and `tracked_credentials=0`; `/readyz` reported `status=ready`. This verifies public availability, not current deployed SHA, saved provider keys or successful inference.
- [x] Post-deploy public smoke test confirmed the Gemini guide no longer contains /aimode and explains exact provider/model billing labels and per-model consent.
- [ ] Provider inference, authenticated OAuth, and owner-controlled Discord journeys remain separate acceptance gates.
- [ ] Verify restart persistence for SQLite, provider credentials, emoji map, provider intelligence and dashboard sessions.
- [ ] Complete a live Discord command and authenticated dashboard smoke test after the latest deployment.

## Priority 0 — live account acceptance

- [ ] Complete a real Discord OAuth login, callback, logout, session expiry/revocation and two-account isolation test. Remote unauthenticated fetches cannot complete the OAuth flow.
- [ ] Test dashboard provider connect/test/update/remove, backup keys, Free/Paid consent, Playground and Template Studio with two separate Discord accounts.
- [ ] Run one successful personal provider inference with a user-owned key and verify no cross-user or global-key fallback.
- [ ] Run one successful operator/shared OpenRouter Discord inference without exposing or copying the key.
- [ ] Run live image generation using each configured provider (Cloudflare Workers AI, AI Horde, Z.AI and any configured fal route), including invalid-key and quota-exhaustion cases.
- [ ] Run live Great Sage TTS with the configured Deepgram key; listen to the sample for clarity, pacing and voice identity. Current fixed identity is Deepgram Flux Cliff at default speed 1.00x with per-user `/settings voice` speed controls. PR #190 adds safe fallback when preference storage is unavailable. Live audio quality still requires owner listening acceptance.
- [ ] Verify shared image/voice daily limits, personal-key quota isolation, UTC reset behavior and restart persistence.
- [ ] Exercise the current synced global slash-command catalog in an owner-controlled test guild, including /settings provider indicators, Regenerate/Shorter replacement behavior, Stop cleanup and all 78 Ash actions.

## Priority 1 — AI routing, quotas and spend protection

- [x] Separate Free / Conditional Free / Paid / Unverified metadata from command-level mode switches; do not reintroduce /aimode auto/free/paid.
- [x] Automatic provider/model selection uses authorized credentials and model eligibility; paid auto-failover remains off by default and requires explicit consent.
- [x] Personal Discord token budgets now use atomic SQLite reservations. Unknown provider usage is charged conservatively up to the reserved ceiling.
- [x] Dashboard same-user requests are serialized across usage check, inference and usage persistence for the current single-process Wispbyte deployment.
- [x] Anthropic and dashboard inference now receive the configured output-token cap.
- [ ] If the dashboard is ever scaled to multiple Python/API processes, replace the in-process per-user lock with durable SQLite reservations before scaling.
- [ ] Verify every native adapter forwards and honors output caps. Token estimates and caps are not a guaranteed currency-denominated spend ceiling.
- [ ] Verify provider quota exhaustion suggestions, eligible failover, no fallback after user-visible output, and exact paid-model consent with live provider accounts.
- [ ] Verify account-specific billing classifications for all providers; never assume a model is free because a public list labels it free.

## Priority 2 — Discord and media quality

Command-count convention: Wispbyte startup reports top-level global slash-command entries. The public live registry flattens nested subcommands and includes message context-menu actions; these are different counting layers. The pre-consolidation baseline was 76 top-level entries and 89 flattened actions. After PR #199, the confirmed live catalog reports 38 top-level application-command entries (36 slash roots plus 2 message context menus) and 84 flattened application actions. PR #203 is expected to reduce this to 37 entries (35 slash roots plus 2 context menus) while retaining 84 flattened actions. The root count is derived from the first segment of each flattened command name; startup logs count root entries separately. The design target remains approximately 35 top-level entries while retaining useful nested actions.

- [ ] Owner-controlled acceptance for the current post-PR #193–#198 top-level slash-command catalog (52 slash roots plus 2 context menus, 84 flattened actions) and its nested actions, permission checks, ephemeral/private responses, rate limits and mobile layouts.
- [ ] Confirm Regenerate and Shorter edit the existing response instead of posting duplicate messages.
- [ ] Confirm Thinking indicators clear on success, failure, cancellation and timeout.
- [ ] Confirm Stop halts generation and cleans up the status message.
- [ ] Confirm all 78 Ash actions, including ash hug, use the intended large GIF display, safe mentions and correct action mapping.
- [ ] Confirm image payload decoding, size/type validation, attachment delivery and safe provider errors.
- [ ] Confirm Great Sage TTS is intelligible, consistently encoded and delivered; collect owner listening feedback before changing the fixed voice.

## Priority 3 — dashboard, privacy and legal

- [x] Dashboard privacy placeholder replaced with a privacy center linking to Privacy Notice and Terms.
- [x] Privacy center accurately describes /export as current-channel-only and warns that shortening /retention immediately purges older messages.
- [x] Usage Insights distinguishes provider-reported from estimated usage requests; token totals are explicitly not a billing record.
- [ ] Complete browser-based Discord OAuth and two-account isolation tests.
- [ ] Complete CSRF, origin, cookie, session revocation and authorization testing on every dashboard mutation.
- [ ] Complete qualified Philippines legal review of the Privacy Notice, Terms, cookies/analytics, age policy, retention/deletion schedule, subprocessors, data locations/transfers, moderation retention and marketplace/IP terms.
- [ ] Assess DPA/NPC status and roles (PIC/PIP); confirm the individual operator's DPO designation/de facto DPO treatment. Under NPC Circular 2022-04, assess mandatory DPS/DPO registration triggers: 250+ employees; sensitive personal information of 1,000+ individuals; processing likely to pose risk to rights/freedoms; and automated decision-making/profiling systems (always register). If not mandatory, determine whether voluntary registration or the notarized sworn declaration/undertaking is required. Confirm 20-day initial and 10-day update deadlines where applicable. Sources: [NPC Circular 2022-04](https://privacy.gov.ph/wp-content/uploads/2023/05/Circular-2022-04-2.pdf), [NPC registration FAQ (updated 5 January 2026)](https://privacy.gov.ph/pips-and-pics/faqs/), [NPC DPO guidance](https://privacy.gov.ph/pips-and-pics/5-pillars-of-compliance/).
- [ ] Have counsel assess whether the Template Marketplace, any e-marketplace functions, and any future subscriptions/sales/commissions fall within RA 11967 and its IRR; implement covered online-merchant/digital-platform obligations before any in-scope transactions. Sources: [DTI ITA IRR](https://ecommerce.dti.gov.ph/implementing-rules-and-regulations/), [RA 11967](https://elibrary.judiciary.gov.ph/thebookshelf/showdocs/2/96902).
- [ ] Confirm the public privacy-request contact channel. The currently published contact must be reviewed against the owner's anonymity preference and legal disclosure obligations; do not publish private identity details without explicit approval.
- [ ] Review third-party image, font, icon, emoji, GIF and source-code licenses and preserve required attribution. Apache-2.0 covers repository code only; it does not clear third-party assets.
- [ ] Confirm whether the operator's privacy/controller disclosures and any Philippines NPC registration or DPO obligations apply with qualified counsel. This roadmap is not legal advice or legal certification.

## Priority 4 — security, automation and data recovery

- [x] CodeQL runs in GitHub Actions; Dependabot and stale automation configuration exist.
- [ ] Verify active repository installations and first scans for CodeRabbit, SonarQube Cloud, GitGuardian, Snyk, Imgbot and All Contributors. Do not treat a config file as an active integration.
- [x] Main branch protection/ruleset is active: PRs required, required checks enforced, conversation resolution required, force-push and deletion blocked, bypass list empty. Strict up-to-date checks remain off and should be considered as a separate tightening change.
- [x] SQLite online-backup helper exists at scripts/db_maintenance.py; it uses SQLite's backup API and integrity checks.
- [ ] Verify a protected, writable, persistent, encrypted off-host backup destination and retention policy.
- [ ] Download/verify the current Wispbyte snapshot from the Wispbyte panel. Wispbyte's Free plan help states snapshots are off-node every 14 days and keeps only the latest one; a restore replaces all server files.
- [ ] Run backup/restore drills only on isolated temporary copies. Never run restore against production without a separate reviewed recovery plan and explicit owner approval.
- [ ] Back up the exact existing MASTER_KEY separately in a secure vault; never rotate it as part of routine deployment.
- [ ] Verify dependency/container supply-chain findings and incident response procedures.

## Current user-dependent gates

These require account-owner interaction or a legal/provider decision; do not fabricate completion:

1. Refine the saved GitHub ruleset to require up-to-date branches before merging (strict status checks).
2. Discord sign-in in a browser session so OAuth, dashboard account isolation and owner-controlled command/media acceptance can be tested.
3. Provider-account acceptance and listening feedback for live image/TTS; secrets must stay in Wispbyte or the user's own provider setup.
4. Owner confirmation of a privacy contact channel compatible with the anonymity preference and legal obligations.
5. Owner/legal counsel review of public policies and third-party asset licensing.
6. Owner download/verification of Wispbyte's snapshot and choice of an encrypted off-host backup destination.

## Safety rules

- Never expose tokens, API keys, OAuth secrets, database contents, private keys, server addresses or internal account identifiers.
- Never rotate MASTER_KEY, change the production DB path, delete production data or run a production restore without a separately reviewed recovery plan and explicit owner approval.
- Do not install local models, reintroduce Bifrost, enable video generation or move production off Wispbyte without an explicit architecture decision.
- Keep offline tests, CI checks, public HTTP health, live provider acceptance and authenticated user journeys clearly distinguished.


## P0 compatibility regression — 30 December 2026

- [ ] Restore standalone `/reset` and `/compare` while retaining their convenient `/ask` panel controls.
- [ ] `/reset` must clear only the requesting user's current-channel history and confirm privately.
- [ ] `/compare` must delegate to the existing comparison implementation and preserve provider authorization, exact-model paid/unverified consent, per-user request limits and atomic token-budget reservations.
- [ ] Add production-cog wiring assertions for both root commands and `/compare` parameters.
- [ ] Keep README, website static fallback and live command-registry documentation aligned with the runtime-generated catalog.
- [ ] Require Python/unit tests, TypeScript tests, Docker build and CodeQL to pass on the exact latest PR head. Do not merge or deploy without explicit release approval.

Evidence: main SHA `f2517b55a8afc7b90f36869416c8ba87eb7de3d4`; live catalog 83 actions; PR #204 is the only pre-existing open PR and its base is stale. See the 30 December engineering run entry in the implementation roadmap.


## Engineering run — 31 December 2026

- Fresh GitHub inspection reconfirmed main SHA `f2517b55a8afc7b90f36869416c8ba87eb7de3d4`, signed commit dated 27 December 2026. Recursive tree: 583 entries, not truncated; 7 workflow files. Re-read README, `docs/INDEX.md`, `docs/PROJECT_MAP.md`, this roadmap, `tasks/plan.md`, command registry, tests and CI workflow definitions.
- Main exact-SHA workflows passed: Tests run 52100106272, Docker build run 52100106121, CodeQL run 52100106197. Open PR inventory: #204 and #206. PR #204 head `965178f5c20b36d55b6cb4791a03f94a6c6e5f34` has Tests, Docker and CodeQL successful but retains stale base `c790d51835992b3e44acecd99ee170c0dbdc6618` and is not mergeable; leave open pending owner/review decision.
- Fresh Firecrawl checks on 31 December: homepage, `/healthz`, `/readyz`, and `/api/v1/commands` all returned HTTP 200. The live catalog still reports 83 flattened actions and lacks standalone `/reset` and `/compare`. Do not expose operational details from health payloads or infer deployed SHA from HTTP health.
- PR #206 initially failed its Python suite on exact head `01d90e415baf6790c9362f010e1f6f723f7a8409`: 1,041 tests ran, with one stale negative assertion in `tests/test_help_status.py` requiring `compare_cmd` not to exist. TypeScript tests, Docker build and CodeQL passed on that same head. The failure was a test-contract contradiction, not a command implementation failure.
- Updated that regression test to require both `compare_cmd` and the shared `run_compare` path. New exact head: `319f68cc3b95f64564399d56bb5f6a75adc327a4`. The PR-head workflow query returned no runs at the time of this check; exact-head CI must be rechecked and must pass before this phase is accepted.
- Reviewed PR #206 diff: `/reset` clears only the invoking user's current-channel history and responds privately; `/compare` delegates to `run_compare`, retaining existing provider authorization, exact-model consent and token-budget protections. Existing `/ask` controls remain. No schema or database migration, credential, production setting or deployment change.
- Wispbyte AI Pass remains inactive; deployment history and deployed commit cannot be verified. No console output read; no production action, merge or deployment performed. Keep Deepgram Flux Cliff as the sole Great Sage voice; no video generation.

Acceptance gates: run Python/TypeScript tests, Docker build and CodeQL on exact PR #206 head `319f68cc3b95f64564399d56bb5f6a75adc327a4`; review the resulting diff and command permission/scope semantics; retain draft status until all required checks pass. Release still requires separate explicit owner approval.


## Engineering run — 1 January 2027

- Fresh GitHub inspection: canonical repository `AshenAI-Project/AshenAI`; `main` remains `f2517b55a8afc7b90f36869416c8ba87eb7de3d4` (signed commit dated 27 December 2026). Full recursive tree contains 583 entries, `truncated=false`, with 45 top-level paths and 7 workflow files. Re-read README, `docs/INDEX.md`, `docs/PROJECT_MAP.md`, roadmap, task checklist, command registry and the active Tests, Docker and CodeQL workflow definitions.
- Main exact-SHA workflow runs remain successful: Tests `52100106272`, Docker build `52100106121`, CodeQL `52100106197`.
- Open PR inventory: #206 and #204. PR #206 head `2b92adeeeec6d20dbc606bd0e7ce74fd061c1523` is mergeable and remains draft. Its exact-head Tests run `52872059100` passed both Python unit tests and TypeScript tests; Docker build `52872059090` passed (the Docker Hub login/push step was skipped for the pull request); CodeQL `52872059081` passed. All required jobs completed successfully.
- PR #206 review confirms `/reset` clears only the invoking user's current-channel scope and replies privately. `/compare` delegates to the existing `run_compare` implementation, retaining supported-provider validation, allowed-channel checks, exact-model authorization, personal request limits and a two-request token-budget reservation. Existing `/ask` controls remain. Eight files changed: README, `bot/commands.py`, roadmap, command registry, task checklist, two regression-test files and website command reference. No database schema, credentials, secrets or production settings changed.
- PR #204 head `965178f5c20b36d55b6cb4791a03f94a6c6e5f34` still has successful Tests `52092015879`, Docker `52092015872` and CodeQL `52092015921`, but its base is stale and GitHub reports it not mergeable. Leave it open; do not merge.
- Fresh public Firecrawl checks on 1 January: homepage, `/healthz`, `/readyz` and `/api/v1/commands` returned HTTP 200. The live command registry still reports 83 actions and does not contain standalone `/reset` or `/compare`, confirming that PR #206 is not yet reflected in the live runtime. Do not disclose health-response internals or infer the deployed commit from HTTP health.
- Wispbyte deployment history and deployed commit remain unverified. No console output was read, and no production configuration, database, deployment or restart was changed.

Acceptance gates: retain PR #206 as draft until owner review of Discord command registration/sync and live behavior. Its current exact-head CI is green, but this does not prove deployment or authenticated Discord acceptance. Release still requires separate explicit owner approval. Keep Wispbyte as the only production host, Deepgram Flux Cliff as the sole Great Sage voice, no voice picker, and no video generation.

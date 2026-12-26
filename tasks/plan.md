# AshenAI — active end-to-end completion checklist

**Current verified checkpoint:** 26 December 2026 — latest deployed commit `71b36f67928d7f43701543749a1f04dfebab13d2` is live on Wispbyte; deployment, startup, public homepage/dashboard shell, `/healthz`, `/readyz`, Tests, Docker build and CodeQL are verified. See the latest production checkpoint at the end of this file.
**Canonical repository:** `AshenAI-Project/AshenAI`  
**Production host:** Wispbyte only  
**Current production state:** server running; Discord gateway connected; 73 slash commands synced; 114 application emojis available. Full provider, OAuth, media and owner-controlled Discord acceptance remain open. Do not treat service health as provider inference proof.
**Canonical repository:** `AshenAI-Project/AshenAI`  
**Production host:** Wispbyte only  
**Main:** contains PR #156 and the subsequent release-checkpoint documentation updates. **Live deployed commit:** not verified. Wispbyte AI Pass is expired (0 minutes), so deployment status and health cannot currently be read through the connection.

This file is the authoritative current checklist. Older audit reports and historical roadmap snapshots are not current acceptance evidence.

## Completed repository work

- [x] PR #114 — AshenAI developer plugin and Codex/ChatGPT workflow integration merged.
- [x] PR #116 — GitHub automation and security integration configuration merged.
- [x] PR #121 — validated Dependabot and GitHub Actions dependency refresh merged; stale action v11 and upload-artifact v7.0.2 are pinned to reviewed immutable SHAs.
- [x] PR #122 — legal/privacy readiness baseline merged as documentation-only scope. Added conditional Privacy Notice/Terms, pseudonymous operator disclosures, Philippines NPC individual PIC/PIP de facto DPO guidance, automated decision-making/profiling registration assessment and sworn declaration/undertaking checks, plus regression coverage. Merge is not legal certification, a determination of registration applicability, or launch/monetization approval.
- [x] Six third-party integrations reported installed by the repository owner: CodeRabbit, SonarQube Cloud, GitGuardian, Snyk, Imgbot and All Contributors. Their active scans/reviews and repository scope still need operational verification.
- [x] PR #123 post-merge Python/TypeScript tests, CodeQL and Docker image build passed on commit `5bbf1137d79794b499c5f6f66573fac6ad538b46`.
- [x] PR #124 post-merge Python/TypeScript tests, CodeQL and Docker image build passed.
- [x] Wispbyte GitHub deployment is enabled for `AshenAI-Project/AshenAI`, branch `main`, repository root; install step is `pip install -r requirements.txt`.
- [x] Historical Wispbyte deployment metadata confirmed PR #128 commit `dc0c705` at that checkpoint; this is not evidence that current main `d067487` is live.
- [ ] Verify Wispbyte live SHA and health for current main `1aea4cb`; the last confirmed live commit in historical evidence is `d7a2f26`. The AI Pass must be renewed before read-only deployment checks can run.
- [x] After PR #128 deployment, public homepage, `/healthz`, and `/readyz` returned HTTP 200; both health endpoints reported bot and gateway ready. This is service health evidence, not proof of provider/OAuth acceptance.
- [ ] Complete a real browser-based Discord OAuth sign-in. A remote fetch of `/auth/discord` ended in HTTP 403; confirm the exact redirect URI in the Discord Developer Portal and test the full callback/session flow.
- [x] Active runtime uses the in-process Python gateway. Bifrost/Render is not required.
- [x] Video generation remains out of scope. Great Sage remains one fixed masculine Deepgram Flux Cliff voice.
- [x] AI/TTS architecture remains hosted-provider/API-only; no local model runtime or model files are installed or planned.

## Priority 0 — verify third-party integrations

- [ ] Confirm each of the six installed apps is enabled for the AshenAI repository, not merely installed on the organization.
- [ ] Confirm `main` is protected by a branch rule requiring pull requests and passing checks. The repository rulesets API currently returns an empty list; branch-protection details could not be read with the connected GitHub permissions, so do not assume direct pushes are blocked.
- [ ] Complete any required service-side onboarding, organization binding, project creation, and repository import.
- [ ] Verify CodeRabbit review runs on a test PR. The bot reports automatic reviews are unavailable for this repository because it has fewer than 10 stars; a manual `@coderabbitai review` request did not produce a review. CodeRabbit Verify also reports that a billing admin must review Agent access. Keep the repo's existing `drafts: false` policy; do not claim a completed review until a review result is visible. Confirm its review policy does not auto-merge.
- [ ] Verify SonarQube Cloud project binding and first analysis; resolve quality-gate failures.
- [ ] Verify GitGuardian repository/history scan and secret-alert routing.
- [ ] Verify Snyk repository import, dependency scan and actionable alert routing.
- [ ] Verify Imgbot runs on a test image change and review its proposed optimizations.
- [ ] Verify All Contributors can add a test contribution without corrupting README markers.

## Priority 1 — AI provider and gateway acceptance

- [ ] Audit all 21 registered chat provider adapters against current official API contracts, supported auth, model IDs, streaming and error handling.
- [x] Add an evidence-backed model-catalog contract matrix for all 21 adapters; enable only documented catalogs, use separate DeepSeek/Cohere/Gemini roots, xAI/Anthropic-specific paths/auth, and Fireworks curated fallback, filter Gemini to generation-capable models, and keep unverified providers on curated fallback (PR #133 merged; exact-head and post-merge Tests, Docker and CodeQL passed).
- [x] Extend discovery refresh to the two `awesome-free-llm-apis` catalogs plus the structured MIT-licensed `freellm-apis` directory; record FreeLLMAPI as a reference-only source because its live catalog is distributed through its own signed-feed product. All imported claims remain unverified and non-routable.
- [x] PR #133 merged the 21-provider model-catalog contract audit, with documented catalog URLs/auth, curated fallbacks where official list endpoints are unverified, and capability filters. Exact-head and post-merge Python/TypeScript, Docker and CodeQL checks passed.
- [ ] Continue refreshing provider-intelligence metadata against official provider documentation. Discovery must remain informational until an adapter and billing/capability evidence are verified.
- [ ] Verify the Free/Paid boundary for every route: Free is the default, paid models require explicit opt-in, and exhausted Free routes never silently switch to paid. PR #136 added personal media guards across Discord setup/generation and dashboard test/save paths. PR #138 removed account-tier-dependent Groq, Gemini and SambaNova models from the personal Free allow-list; remaining live provider and dashboard acceptance tests are still required.
- [ ] Verify provider failover across eligible personal credentials and configured providers; never fail over after user-visible streamed output begins.
- [ ] Verify credential encryption, per-user isolation, backup-key priority, disable/remove/reset behavior, and redacted logs.
- [ ] Verify OpenRouter OAuth state/PKCE, one-time callback handling, encrypted persistence, dashboard return path, and revocation.
- [ ] Verify dashboard inference never uses the operator's global OpenRouter credential.
- [ ] Confirm provider dashboard status, selected model, quota signals and connection-test results stay synchronized.

## Priority 2 — image generation and Great Sage voice

- [ ] Run live `/imagine` acceptance for each configured image provider (fal.ai, Cloudflare Workers AI, Z.AI GLM-Image and AI Horde) with valid and invalid credentials.
- [ ] Verify image response decoding for raw bytes, base64 JSON, content type, size limits, redirects, and Discord attachment delivery.
- [ ] Investigate any invalid provider payload or provider-specific HTTP 400/429 errors using sanitized diagnostics.
- [ ] Run live `/speak` acceptance with a personal Deepgram key and the configured shared/environment route.
- [ ] Verify Great Sage audio is audible, complete, correctly encoded, intelligible and consistently uses Flux Cliff at the pinned measured pace.
- [ ] Verify audio size/format validation and graceful provider/Discord delivery errors.
- [ ] Verify shared media allowance: 10 image and 10 voice generations per user per UTC day, plus aggregate operator safety ceilings; personal keys must use the user's own provider quota and must not consume shared counters.
- [x] Add unit regression coverage for shared quota reservations, aggregate/per-user caps and refund behavior in `tests/test_media_quota.py`.
- [x] Add transactional reservation/refund regression tests, including concurrent reservations, failed-request rollback and UTC-day behavior; latest exact-head Python suite passed (890 tests).
- [ ] Complete live provider-backed quota acceptance and restart-persistence verification.

## Priority 3 — Discord interaction and command quality

- [ ] Exercise all 73 currently synced slash commands in an owner-controlled test guild; verify permission checks and ephemeral/private behavior.
- [ ] Verify Regenerate and Shorter edit/replace the prior bot response rather than creating a second response.
- [ ] Verify Continue, Delete, rating buttons and Stop work after interaction delays and bot restarts where supported.
- [ ] Verify Thinking indicators always clear on success, failure, cancellation and timeout.
- [ ] Verify streaming edits respect Discord rate limits and message length; ensure no duplicate or truncated output.
- [ ] Verify `/setup`, `/help`, `/about`, `/keys`, `/privacy`, `/revoke` and media setup flows on Android/mobile Discord.
- [ ] Verify all 78 Ash actions, including `ash hug`, display the intended GIF at an appropriate size and use safe mention handling.

## Priority 4 — website, dashboard and OAuth

- [ ] Complete Discord OAuth login/logout and session expiry/revocation.
- [ ] Test account isolation across two separate Discord accounts, including servers, templates, providers, usage and credentials.
- [ ] Test CSRF, origin policy, cookie flags, authorization checks and rate limits on every state-changing endpoint.
- [ ] Test provider connect/test/update/remove, backup keys, Free/Paid policy, Playground and usage insights.
- [ ] Test Template Marketplace/Studio preview, apply, partial failure recovery and rollback in a disposable test guild.
- [ ] Verify My Servers, server settings and dashboard data against live Discord state.
- [ ] Complete mobile layout, keyboard navigation, contrast, accessible names, loading states and error recovery.
- [ ] Verify the website and dashboard are served from the same Wispbyte deployment and report accurate health/readiness.

## Priority 5 — security, data safety and operations

- [ ] Review CodeQL, Dependabot, Snyk, SonarQube and GitGuardian findings; triage false positives with documented rationale.
- [ ] Complete the SQLite WAL-aware backup/restore implementation review, including source/destination sidecar and symlink protections.
- [ ] Run backup and restore drills only against isolated temporary copies; verify integrity and website staging.
- [ ] Define an encrypted off-host backup destination and retention policy before enabling production backups.
- [ ] Verify privacy export, deletion, key revocation, data retention and moderation-case anonymization end to end.
- [ ] Inventory retained legacy Cloudflare Worker, D1/KV resources and callback traffic. Do not delete or migrate them until users, stored credentials and external consumers have a safe migration/revocation path.
- [ ] Review dependency and container supply-chain findings; pin or constrain critical dependencies and document upgrade policy.
- [ ] Test Wispbyte restart recovery, persistent SQLite state, disk headroom, health/readiness and rollback procedure.
- [ ] Wispbyte AI Pass has expired again; renew before read-only status/deployment verification can resume.

## Priority 6 — legal, licensing and public release

- [ ] Complete legal launch gates separately from the documentation baseline: verify controller disclosures, provider/subprocessor and data-location inventory, retention/deletion schedule, age/cookie policy, transfer safeguards, request/breach operations, NPC DPO/registration route and qualified legal review. Merging the readiness checklist is not legal certification or launch approval.
- [ ] Review third-party image, font, icon, emoji, GIF and source-code licenses; preserve attribution and required notices.
- [ ] Obtain jurisdiction-appropriate legal review of Privacy Notice, Terms, cookies/analytics and age policy.
- [ ] Preserve the public maintainer alias `xykel`; do not publish private identity or personal contact details.
- [x] Apache-2.0 license file and package metadata are present for repository code.
- [ ] Review third-party asset/dependency licensing and confirm ownership/compatibility before treating the entire bundled distribution as cleared.

## Pull-request checkpoint — 26 December 2026

- [x] PR #124 merged by squash: [merge commit `15b1c1ecb1b556b97dcd5b962e22ee0492c61d8b`](https://github.com/AshenAI-Project/AshenAI/commit/15b1c1ecb1b556b97dcd5b962e22ee0492c61d8b).
- [x] PR #124 post-merge push workflows (Tests, Docker image build/publish, CodeQL) passed.

- [x] PR #122 merged by squash: [merge commit `7fd666a5b3cf65e18c5db0a305edb8269141d5af`](https://github.com/AshenAI-Project/AshenAI/commit/7fd666a5b3cf65e18c5db0a305edb8269141d5af).
- [x] PR #123 merged by squash: [merge commit `5bbf1137d79794b499c5f6f66573fac6ad538b46`](https://github.com/AshenAI-Project/AshenAI/commit/5bbf1137d79794b499c5f6f66573fac6ad538b46).
- [x] PR #123 post-merge `push` workflows all completed successfully: Python/TypeScript tests, Docker image build/publish and CodeQL.
- [x] Repository-scoped open-PR search currently returns zero open PRs.
- [ ] Confirm the live Wispbyte deployment SHA and health. The AI Pass has expired again; current deployment metadata cannot be checked, so the live SHA for `498a9c96` remains unverified.

## Release gate

- [x] Legal baseline was delivered on isolated PR #122 and merged after exact-head checks passed; no direct push to `main` was made.
- [x] PR #122 exact head `577b5f67` passed Python, TypeScript, CodeQL and Docker workflow before merge.
- [x] Post-merge push checks on `5bbf1137` passed: Tests, Docker image build/publish and CodeQL.
- [ ] Wispbyte live deployment SHA and health confirmation remain pending because the AI Pass has expired again.
- [ ] Dependency/security integration scans (SonarQube, GitGuardian, Snyk and CodeRabbit review) are operational and clean.
- [ ] Owner-controlled Discord, OAuth, provider, media, quota, dashboard and recovery acceptance passes.
- [ ] Confirm that configured Wispbyte auto-deploy completed for current main; current deployment evidence is pending until the AI Pass is renewed.
- [ ] After release, verify deployed SHA and health using deployment metadata and safe health endpoints.
- [ ] Publish release notes and update this checklist with evidence, not assumptions.

## Safety boundaries

- Wispbyte is the only production host.
- Never expose secrets, tokens, private keys, database contents or server addresses.
- Never rotate `MASTER_KEY`, change the production database path, or run restore operations against production without a separately reviewed recovery plan and explicit approval.
- Provider discovery does not prove free billing, availability or production readiness.
- A green CI run or running process does not prove live provider/media/OAuth behavior.


## Release checkpoint — PRs #127–#128 (26 December 2026)

- [x] PR #127 merged by squash: Cohere chat remains on the official OpenAI-compatible chat base while model discovery uses Cohere's official /v1/models catalog endpoint; exact-head tests, Docker and CodeQL passed; post-merge Tests, Docker and CodeQL passed.
- [x] PR #128 merged by squash: Cohere model discovery filters with endpoint=chat and requests the documented maximum page_size=1000; exact-head Python/TypeScript tests, Docker and CodeQL passed.
- [x] PR #128 merge commit: dc0c705264ee85f1ae4b1570de3384e88ad7818f.
- [x] PR #128 post-merge Python/TypeScript tests and Docker image build completed successfully.
- [x] PR #128 post-merge CodeQL completed successfully.
- [x] PR #129 exact-head and post-merge Python/TypeScript, Docker and CodeQL checks all passed.
- [x] Wispbyte automatic deployment of dc0c705 completed successfully; live deployment metadata matches the merge commit.
- [x] Public homepage, /healthz, and /readyz returned HTTP 200 after deployment; bot and gateway readiness were true.
- [ ] Complete the broader chat, streaming, error, capability and billing contract audit for all 21 provider adapters. PR #133 documents model-catalog endpoints/auth and uses curated fallback where official catalog contracts are not verified; this does not complete the broader adapter audit.
- [x] PR #133 provider model-catalog audit merged as `d0674871b7f67c690b5f7ea8cac36e6dae9d9a9b`; exact-head and post-merge Tests, Docker and CodeQL passed.


## Release checkpoint — PR #129 and PR #133 (26 December 2026)

- [x] PR #129 merged as `752bc4d7ca252915e1ddab65c874c122c6dacd43`; streamed credential failover stops after first emitted delta, with a truthful retry message.
- [x] PR #129 exact-head and post-merge Python/TypeScript tests, Docker and CodeQL passed.
- [ ] Current Wispbyte live SHA is not verified for main `d067487`; retain the latest confirmed live commit evidence separately until status checks are available.
- [x] PR #133 merged after exact-head and post-merge Python/TypeScript, Docker and CodeQL success.


## Release checkpoint — PR #133, #136 and #137 (26 December 2026)

- [x] PR #133 merged as `d0674871b7f67c690b5f7ea8cac36e6dae9d9a9b`; exact-head and post-merge Python/TypeScript tests, Docker image build and CodeQL passed.
- [x] Provider catalog contract matrix is now on main. Unknown or unsupported model-list endpoints remain curated fallback rather than being presented as verified.
- [ ] Wispbyte deployment of current main `e5a9fde` remains unverified. The last confirmed live commit is `6b3be48`; the AI Pass expired again. Do not claim current main is live until deployment metadata and health confirm it.
- [x] PR #136 merged: it gates personal paid media keys in Free mode across Discord setup/generation and dashboard test/save paths, updates Z.AI to paid GLM-Image, adds required pseudonymous end-user identity, and migrates stale CogView selections to the current model.
- [x] PR #136 final exact-head `eaa28e64` passed Python/TypeScript tests, Docker build and CodeQL.
- [x] PR #136 squash merge commit is `e5a9fde2ccd61dccb7bd66a7c244ef3b2fbc83cf`; main equals this SHA.
- [x] Post-merge push workflows for `e5a9fde2` all passed: Tests, Docker image build/publish and CodeQL.
- [ ] Verify Wispbyte auto-deploy SHA and health after renewing the expired AI Pass; last confirmed live SHA remains `6b3be48`.


## Release checkpoint — PR #136 merged (26 December 2026)

- [x] PR #136 merged by squash as `e5a9fde2ccd61dccb7bd66a7c244ef3b2fbc83cf`; main equals this SHA.
- [x] Exact-head Python/TypeScript tests, Docker build and CodeQL passed on `eaa28e64`.
- [x] Post-merge Python/TypeScript tests, Docker image build/publish and CodeQL all passed on `e5a9fde2`.
- [x] Personal media Free/Paid checks now cover Discord setup modal, Discord generation, dashboard test endpoint and dashboard save endpoint. Free mode currently allows only explicitly classified free personal media providers; shared operator credentials remain on the capped shared-quota path.
- [x] Z.AI image adapter uses current GLM-Image API and required HMAC-derived pseudonymous end-user ID; legacy CogView saved selections fall back to the current catalog model.
- [x] Provider documentation and this checklist distinguish GLM-Image paid pricing from unverified account billing for Z.AI text models.
- [x] Open PR search returned zero after merge.
- [ ] Wispbyte live SHA and health remain unverified. The AI Pass has expired again; last confirmed live SHA before this merge was `6b3be48`. No manual restart or deployment was performed.


## PR #138 checkpoint — account-tier Free-mode safety (26 December 2026)

- [x] PR #138 merged: https://github.com/AshenAI-Project/AshenAI/pull/138. It removes Groq, Gemini and SambaNova models from the personal Free-mode allow-list because their no-charge tiers depend on account/project billing state that AshenAI cannot inspect.
- [x] PR #138 keeps those providers/models available in Paid mode after explicit opt-in; personal Free BYOK is limited to OpenRouter's explicit `openrouter/free` route and `:free` model variants.
- [x] PR #138 hardens `free_candidates` so it never returns an unverified or non-free selected model, and adds regression coverage for Free-mode blocking and Paid-mode failover.
- [x] Exact-head Python/TypeScript tests, Docker and CodeQL passed before merge.
- [x] Post-merge Python/TypeScript tests, Docker image build/publish, CodeQL and provider-intelligence refresh all passed on `498a9c96`.
- [ ] Wispbyte AI Pass is expired; current main deployment SHA remains unverified.


## Release checkpoint — PR #138 merged (26 December 2026)

- [x] PR #138 merged by squash as `498a9c961fb20e895156e8e21060b6252db532c4`; main equals this SHA.
- [x] Exact-head Python/TypeScript tests, Docker build and CodeQL passed before merge.
- [x] Post-merge Python/TypeScript tests, Docker image build/publish, CodeQL and provider-intelligence refresh all passed.
- [x] Personal BYOK Free mode now permits only OpenRouter's explicit `openrouter/free` route and `:free` model variants. Groq, Gemini and SambaNova remain in the provider catalog for Paid mode only because their account billing tier cannot be inspected from an API key.
- [x] Free fallback candidates exclude any selected model not explicitly allow-listed; Free-mode failover skips account-tier-dependent providers and never escalates to Paid.
- [x] Website guides, README, status facts, provider billing docs and provider policy matrix were updated with official billing evidence.
- [x] Open PR search returned zero immediately after merge.
- [ ] Wispbyte AI Pass has expired again; live deployment SHA and health for current main `498a9c96` remain unverified. Last confirmed live SHA remains `6b3be48`; no manual deploy/restart was performed.


## Release checkpoint — PR #143 deployed (26 December 2026)

- [x] PR #141 in-place Regenerate/Shorter behavior is on main.
- [x] PR #143 amber animated loading state is on main as commit `23826390cd773df93dfeb113828120f27ed9f622`.
- [x] Wispbyte auto-deploy from `main` completed successfully; live commit `2382639`, pull/install/restart all succeeded.
- [x] Wispbyte server `f8cd3bb0` was running at 14:17 PHT; 73 slash commands synced and 114 application emojis were available.
- [ ] Production console exposed a Components V2 error in the Starter “Connect my own provider” action: legacy `content` was sent together with a Components V2 LayoutView. Fix and regression tests are proposed in PR #144.
- [ ] Production console also showed a failed OpenAI connection test due to exhausted provider credits. This is a provider-account billing/quota failure, not proof of a successful inference route. Verify that the failure is safely reported and that no key is saved.
- [ ] Production console showed a deleted/unknown ephemeral source message while restoring the setup card after a failed connection test. PR #144 adds a follow-up fallback when the source message no longer exists.
- [ ] Live provider-backed chat/image/voice, OAuth, and authenticated dashboard acceptance remain owner-controlled release gates. Do not mark these complete based on service health or CI.
- [ ] Main branch is still unprotected according to the last verified GitHub branch metadata; no branch-protection write action is available through the connected GitHub integration. Configure required PR/CI rules in GitHub repository settings.


## Release checkpoint — PR #144 merged and deployed (26 December 2026)

- [x] PR #144 merged by squash as `d7a2f2631464519396a8f65f23867e019f65f492`.
- [x] Exact-head Python/TypeScript tests passed; Docker build passed. CodeQL was still running at the latest check and must be confirmed separately.
- [x] Wispbyte auto-deploy of `d7a2f26` completed successfully; pull, dependency install and restart reported done.
- [x] Post-deploy public homepage and dashboard shell loaded; `/healthz` and `/readyz` subsequently returned `bot_ready=true` and `gateway_ready=true`.
- [x] PR #144 fixes the Starter BYOK Components V2 invalid-content response and setup-card NotFound recovery, with regression tests.
- [ ] Owner-controlled Discord test of the Starter BYOK flow and failed-key setup fallback remains required; production console cannot be used as a substitute for an interaction test.
- [ ] The current public health snapshot reported `tracked_credentials=0`; no successful live provider inference has been verified after redeploy. Use an eligible, user-controlled provider key and verify a successful response without exposing the secret.
- [ ] Discord OAuth requires a logged-in user session; authenticated sign-in, callback, session revocation and two-account isolation remain unverified.
- [ ] Main branch protection is still disabled/absent per the last verified repository metadata. Configure PR-only changes and required Tests, Docker and CodeQL checks in GitHub settings.
- [ ] CodeRabbit's check on PR #144 was explicitly skipped because manual review is required for this OSS repository; do not count it as a completed review.


## Release checkpoint — PR #156 merged (26 December 2026)

- [x] PR #156 merged by squash as `1aea4cb983e4e6db20fe6b5a4163198ea5e92c8c`; main contains the paid automatic failover and token-budget safeguards.
- [x] Paid/Unverified automatic fallback is disabled by default and requires both exact provider/model consent and a separate user opt-in. Conditional-Free fallback requires explicit attestation or the separate paid-auto-failover opt-in.
- [x] Added a configurable per-request output-token cap (default 2,048; allowed range 128–8,192) and budget-aware preflight checks for chat and both comparison requests.
- [x] Missing or partial provider usage fields are completed with conservative text-based estimates; Unicode/CJK receives a higher estimate. This remains an approximation, not a currency-denominated bill cap.
- [x] Exact-head Python/TypeScript tests, Docker image build and CodeQL all passed on head `0ce9b0e6cf326d5de6d00846207541fd65765b51`.
- [x] The shared-free fallback path preserves the output-token cap. Final PR head `0ce9b0e6cf326d5de6d00846207541fd65765b51` passed Tests, Docker build and CodeQL before squash merge `1aea4cb983e4e6db20fe6b5a4163198ea5e92c8c`.
- [x] Post-merge PR search returned zero open PRs and zero open issues.
- [ ] Confirm post-merge push workflows for commit `1aea4cb` finish successfully.
- [ ] Renew Wispbyte AI Pass and verify automatic deployment, live SHA, server status, bot health and website/dashboard health. No deployment/restart is claimed yet.
- [ ] Run live provider acceptance with user-owned credentials, including exhausted-key failover, paid-consent denial, Conditional-Free attestation, and usage-report gaps.
- [ ] Add/verify a currency-denominated spend limit only where reliable provider price/charge data is available; do not represent token budgets as a guaranteed bill ceiling.
- [ ] Replace token-budget preflight-only checks with atomic per-user reservations so concurrent chat/compare requests cannot each pass against the same remaining balance; reconcile reservations on success, failure, cancellation and timeout.
- [ ] Explicitly account for non-text inputs (images/audio) where provider usage or pricing metadata supports it; text-only estimates must not be presented as complete multimodal usage.
- [ ] Verify every native adapter actually forwards and honors output-token caps; where an API ignores the cap, disclose the limitation and enforce an application-side output bound where safe.
- [ ] Verify main branch protection and required PR/CI checks in GitHub settings; current connector cannot change branch-protection settings.


## Current production acceptance — 26 December 2026 (supersedes older pending deployment notes)

- [x] Wispbyte AI Pass renewal restored access to server status and deployment metadata.
- [x] Wispbyte server `f8cd3bb0` is running on node `FREE-EU-RO-41`; latest confirmed live commit is `71b36f6` (`71b36f67928d7f43701543749a1f04dfebab13d2`).
- [x] Latest deployment `367be5e4-09d9-4458-a64b-df155a6c51d3` succeeded: Git pull, `pip install -r requirements.txt`, and restart all completed; Wispbyte reported the server running. The brief subdomain-offline window during restart recovered after the bot/API startup completed.
- [x] Production console confirms website mounted, dashboard/API listening on port 9002, Discord gateway connected, 73 global slash commands synced, and 114 application emojis available.
- [x] Public homepage and dashboard shell load at `https://ashenai.freesrv.com/` and `https://ashenai.freesrv.com/dashboard/`.
- [x] Public `/healthz` and `/readyz` both return HTTP 200 with `bot_ready=true` and `gateway_ready=true`.
- [x] Unauthenticated `/api/v1/me` and `/api/v1/dashboard/overview` requests return HTTP 401, as expected for protected dashboard endpoints.
- [x] GitHub Actions for deployed commit `71b36f6` all completed successfully: Tests run `51951186833`, Docker build/push run `51951186847`, and CodeQL run `51951186869` (analysis job passed).
- [x] Repository currently has zero open pull requests and zero open issues.
- [x] Wispbyte resource snapshot after restart: approximately 63 MB of 512 MB RAM and 547 MB of 1 GB disk used; no immediate resource-capacity issue is indicated.
- [x] The production log confirms single-host mode with the Cloudflare relay disabled. The old Wispbyte `/bifrost` directory is empty; no Bifrost directory exists in the current Git tree. Do not delete unrelated Cloudflare account resources or legacy Worker files without a separate dependency/traffic inventory.
- [ ] Live provider inference is not yet verified. The public health payload reports `tracked_credentials=0`; this is not evidence that a provider test or successful inference has occurred. Verify an eligible user-controlled key without exposing it.
- [ ] Complete a real browser-based Discord OAuth login, callback, session revocation and two-account isolation test. The unauthenticated fetch cannot complete this flow; the OAuth route requires a real browser session.
- [ ] Complete owner-controlled Discord acceptance for all 73 commands and mobile interactions, including in-place Regenerate/Shorter, stop/cleanup behavior, setup key-state indicators and all 78 Ash actions.
- [ ] Complete live image and Great Sage voice provider acceptance, including quota accounting, output quality, invalid credentials, provider failures and restart persistence.
- [ ] The public Privacy Notice and Terms explicitly remain preliminary and identify outstanding operator/subprocessor/legal details; the dashboard privacy page is still a placeholder. Qualified Philippines/privacy counsel review and required controller/contact disclosures remain release gates.
- [ ] Branch protection and required PR checks remain unverified because the connected GitHub permissions do not expose branch protection. Configure PR-only main changes and required Tests, Docker and CodeQL checks in repository settings.
- [ ] Verify CodeRabbit, SonarQube Cloud, GitGuardian, Snyk, Imgbot and All Contributors operationally for this repository; installation alone is not scan/review evidence.
- [ ] Per-user daily/monthly token-budget checks in `core/limits.py` are still preflight-based and can race under concurrent personal requests. The separate operator-owned shared Discord free-route uses atomic reservations, but it does not solve personal per-user budget concurrency.
- [ ] Verify output-token cap forwarding and enforcement across all native adapters; token estimates/caps are not a guaranteed currency-denominated spending ceiling.
- [ ] Complete a production backup/restore drill on isolated copies and establish encrypted off-host backup retention before enabling production backup automation.
- [ ] Complete third-party asset/license inventory and legal review before describing the entire bundled distribution or hosted service as legally cleared.


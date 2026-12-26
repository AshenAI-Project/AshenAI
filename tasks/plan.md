# AshenAI — active end-to-end completion checklist

**Verified checkpoint:** 26 December 2026 — PRs #122–#128 merged; main `dc0c705`; Wispbyte live SHA verified  
**Canonical repository:** `AshenAI-Project/AshenAI`  
**Production host:** Wispbyte only  
**Main commit:** `dc0c705264ee85f1ae4b1570de3384e88ad7818f` (PR #128 merge). **Live deployed commit:** `dc0c705`; Wispbyte deployment succeeded and public health/readiness are ready.

This file is the authoritative current checklist. Older audit reports and historical roadmap snapshots are not current acceptance evidence.

## Completed repository work

- [x] PR #114 — AshenAI developer plugin and Codex/ChatGPT workflow integration merged.
- [x] PR #116 — GitHub automation and security integration configuration merged.
- [x] PR #121 — validated Dependabot and GitHub Actions dependency refresh merged; stale action v11 and upload-artifact v7.0.2 are pinned to reviewed immutable SHAs.
- [x] PR #122 — legal/privacy readiness baseline merged as documentation-only scope. Added conditional Privacy Notice/Terms, pseudonymous operator disclosures, Philippines NPC individual PIC/PIP de facto DPO guidance, automated decision-making/profiling registration assessment and sworn declaration/undertaking checks, plus regression coverage. Merge is not legal certification, a determination of registration applicability, or launch/monetization approval.
- [x] Six third-party integrations reported installed by the repository owner: CodeRabbit, SonarQube Cloud, GitGuardian, Snyk, Imgbot and All Contributors. Their active scans/reviews and repository scope still need operational verification.
- [x] PR #123 post-merge Python/TypeScript tests, CodeQL and Docker image build passed on commit `5bbf1137d79794b499c5f6f66573fac6ad538b46`.
- [ ] PR #124 post-merge Python/TypeScript tests, CodeQL and Docker image build are running; verify before marking complete.
- [x] Wispbyte GitHub deployment is enabled for `AshenAI-Project/AshenAI`, branch `main`, repository root; install step is `pip install -r requirements.txt`.
- [x] Wispbyte live commit `dc0c705` matches current main after PR #128 automatic deployment; runtime command/asset counts remain unverified.
- [x] Public homepage, `/healthz` and `/readyz` verified after PR #128 deployment; readiness reports `bot_ready=true` and `gateway_ready=true`. Dashboard and authenticated OAuth acceptance remain open.
- [ ] Complete a real browser-based Discord OAuth sign-in. A remote fetch of `/auth/discord` ended in HTTP 403; confirm the exact redirect URI in the Discord Developer Portal and test the full callback/session flow.
- [x] Active runtime uses the in-process Python gateway. Bifrost/Render is not required.
- [x] Video generation remains out of scope. Great Sage remains one fixed masculine Deepgram Flux Cliff voice.
- [x] AI/TTS architecture remains hosted-provider/API-only; no local model runtime or model files are installed or planned.

## Priority 0 — verify third-party integrations

- [ ] Confirm each of the six installed apps is enabled for the AshenAI repository, not merely installed on the organization.
- [ ] Protect `main` with a branch rule requiring pull requests and passing checks. GitHub currently reports `protected=false` and branch protection disabled; direct pushes are not blocked. Configure this in repository settings before treating PR-only delivery as enforced.
- [ ] Complete any required service-side onboarding, organization binding, project creation, and repository import.
- [ ] Verify CodeRabbit review runs on a test PR. The bot reports automatic reviews are unavailable for this repository because it has fewer than 10 stars; a manual `@coderabbitai review` request did not produce a review. CodeRabbit Verify also reports that a billing admin must review Agent access. Keep the repo's existing `drafts: false` policy; do not claim a completed review until a review result is visible. Confirm its review policy does not auto-merge.
- [ ] Verify SonarQube Cloud project binding and first analysis; resolve quality-gate failures.
- [ ] Verify GitGuardian repository/history scan and secret-alert routing.
- [ ] Verify Snyk repository import, dependency scan and actionable alert routing.
- [ ] Verify Imgbot runs on a test image change and review its proposed optimizations.
- [ ] Verify All Contributors can add a test contribution without corrupting README markers.

## Priority 1 — AI provider and gateway acceptance

- [ ] Audit all 21 registered chat provider adapters against current official API contracts, supported auth, model IDs, streaming and error handling. PR #129 narrows live model discovery to documented provider catalogs; chat transport contracts and live provider acceptance remain open.
- [x] Extend discovery refresh to the two `awesome-free-llm-apis` catalogs plus the structured MIT-licensed `freellm-apis` directory; record FreeLLMAPI as a reference-only source because its live catalog is distributed through its own signed-feed product. All imported claims remain unverified and non-routable.
- [ ] Continue refreshing provider-intelligence metadata against official provider documentation. Discovery must remain informational until an adapter and billing/capability evidence are verified.
- [ ] Verify the Free/Paid boundary for every route: Free is the default, paid models require explicit opt-in, and exhausted Free routes never silently switch to paid.
- [ ] Verify provider failover across eligible personal credentials and configured providers; never fail over after user-visible streamed output begins.
- [ ] Verify credential encryption, per-user isolation, backup-key priority, disable/remove/reset behavior, and redacted logs.
- [ ] Verify OpenRouter OAuth state/PKCE, one-time callback handling, encrypted persistence, dashboard return path, and revocation.
- [ ] Verify dashboard inference never uses the operator's global OpenRouter credential.
- [ ] Confirm provider dashboard status, selected model, quota signals and connection-test results stay synchronized.

## Priority 2 — image generation and Great Sage voice

- [ ] Run live `/imagine` acceptance for each configured image provider (fal.ai, Cloudflare Workers AI, Zhipu and AI Horde) with valid and invalid credentials.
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
- [x] Wispbyte AI Pass renewal is recognized; verify expiry again before the next release window.

## Priority 6 — legal, licensing and public release

- [ ] Complete legal launch gates separately from the documentation baseline: verify controller disclosures, provider/subprocessor and data-location inventory, retention/deletion schedule, age/cookie policy, transfer safeguards, request/breach operations, NPC DPO/registration route and qualified legal review. Merging the readiness checklist is not legal certification or launch approval.
- [ ] Review third-party image, font, icon, emoji, GIF and source-code licenses; preserve attribution and required notices.
- [ ] Obtain jurisdiction-appropriate legal review of Privacy Notice, Terms, cookies/analytics and age policy.
- [ ] Preserve the public maintainer alias `xykel`; do not publish private identity or personal contact details.
- [x] Apache-2.0 license file and package metadata are present for repository code.
- [ ] Review third-party asset/dependency licensing and confirm ownership/compatibility before treating the entire bundled distribution as cleared.

## Pull-request checkpoint — 26 December 2026

- [x] PR #127 — Cohere model catalog uses its documented `/v1/models` base, separate from the OpenAI-compatible chat base; exact-head tests, Docker and CodeQL passed. Squash merge `178e35b5089c332815f13031ae802bf35ae5c7e5`; post-merge tests, Docker and CodeQL passed.
- [x] PR #128 — Cohere catalog filters to `endpoint=chat&page_size=1000`; exact-head tests, Docker and CodeQL passed. Merge `dc0c705264ee85f1ae4b1570de3384e88ad7818f`; post-merge tests and Docker passed, CodeQL finalization was still running at this checkpoint.
- [x] Wispbyte automatic deployment for `dc0c705` succeeded; live SHA matches main. Public homepage, `/healthz` and `/readyz` are responding, with bot and gateway ready.
- [ ] PR #129 — allow-list official model catalogs and correct DeepSeek model-list base URL; exact-head CI pending.

- [x] PR #124 merged by squash: [merge commit `15b1c1ecb1b556b97dcd5b962e22ee0492c61d8b`](https://github.com/AshenAI-Project/AshenAI/commit/15b1c1ecb1b556b97dcd5b962e22ee0492c61d8b).
- [ ] Verify PR #124 post-merge push workflows (Tests, Docker image build/publish, CodeQL).

- [x] PR #122 merged by squash: [merge commit `7fd666a5b3cf65e18c5db0a305edb8269141d5af`](https://github.com/AshenAI-Project/AshenAI/commit/7fd666a5b3cf65e18c5db0a305edb8269141d5af).
- [x] PR #123 merged by squash: [merge commit `5bbf1137d79794b499c5f6f66573fac6ad538b46`](https://github.com/AshenAI-Project/AshenAI/commit/5bbf1137d79794b499c5f6f66573fac6ad538b46).
- [x] PR #123 post-merge `push` workflows all completed successfully: Python/TypeScript tests, Docker image build/publish and CodeQL.
- [x] Repository-scoped open-PR search currently returns zero open PRs.
- [ ] Confirm the live Wispbyte deployment SHA and health. Wispbyte AI Pass remains inactive, so deployment history/status cannot yet be independently checked.

## Release gate

- [x] Legal baseline was delivered on isolated PR #122 and merged after exact-head checks passed; no direct push to `main` was made.
- [x] PR #122 exact head `577b5f67` passed Python, TypeScript, CodeQL and Docker workflow before merge.
- [x] Post-merge push checks on `5bbf1137` passed: Tests, Docker image build/publish and CodeQL.
- [ ] Wispbyte live deployment SHA and health confirmation remain blocked by inactive AI Pass.
- [ ] Dependency/security integration scans (SonarQube, GitGuardian, Snyk and CodeRabbit review) are operational and clean.
- [ ] Owner-controlled Discord, OAuth, provider, media, quota, dashboard and recovery acceptance passes.
- [ ] Confirm that the configured Wispbyte auto-deploy completed for current main; live deployment evidence is unavailable while AI Pass is inactive.
- [ ] After release, verify deployed SHA and health using deployment metadata and safe health endpoints.
- [ ] Publish release notes and update this checklist with evidence, not assumptions.

## Safety boundaries

- Wispbyte is the only production host.
- Never expose secrets, tokens, private keys, database contents or server addresses.
- Never rotate `MASTER_KEY`, change the production database path, or run restore operations against production without a separately reviewed recovery plan and explicit approval.
- Provider discovery does not prove free billing, availability or production readiness.
- A green CI run or running process does not prove live provider/media/OAuth behavior.

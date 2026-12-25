# AshenAI — active end-to-end completion checklist

**Verified checkpoint:** 25 December 2026  
**Canonical repository:** `AshenAI-Project/AshenAI`  
**Production host:** Wispbyte only  
**Main / deployed commit:** `b722015d6dd32366c8563d43d0e24b299270a3b0`

This file is the authoritative current checklist. Older audit reports and historical roadmap snapshots are not current acceptance evidence.

## Verified complete

- [x] PR #114 — AshenAI developer plugin and Codex/ChatGPT workflow integration merged.
- [x] PR #116 — GitHub automation and security integration configuration merged.
- [x] Six third-party integrations reported installed by the repository owner: CodeRabbit, SonarQube Cloud, GitGuardian, Snyk, Imgbot and All Contributors. Their active scans/reviews and repository scope still need operational verification.
- [x] GitHub main-branch Python tests, TypeScript tests, CodeQL and Docker image build passed on `b722015`.
- [x] Wispbyte GitHub deployment is enabled for `AshenAI-Project/AshenAI`, branch `main`, repository root; install step is `pip install -r requirements.txt`.
- [x] Wispbyte deployment of `b722015` completed successfully. Runtime startup logs confirmed the website/API started, Discord gateway connected, 73 slash commands synced, and 114 application emojis available.
- [x] Active runtime uses the in-process Python gateway. Bifrost/Render is not required.
- [x] Video generation remains out of scope. Great Sage remains one fixed masculine Deepgram Flux Cliff voice.

## Priority 0 — verify third-party integrations

- [ ] Confirm each of the six installed apps is enabled for the AshenAI repository, not merely installed on the organization.
- [ ] Complete any required service-side onboarding, organization binding, project creation, and repository import.
- [ ] Verify CodeRabbit review runs on a test PR; current PR comments show automatic review skipped (repository star threshold / bot seat), so no completed CodeRabbit review is claimed. Confirm its review policy does not auto-merge.
- [ ] Verify SonarQube Cloud project binding and first analysis; resolve quality-gate failures.
- [ ] Verify GitGuardian repository/history scan and secret-alert routing.
- [ ] Verify Snyk repository import, dependency scan and actionable alert routing.
- [ ] Verify Imgbot runs on a test image change and review its proposed optimizations.
- [ ] Verify All Contributors can add a test contribution without corrupting README markers.

## Priority 1 — AI provider and gateway acceptance

- [ ] Audit all 21 registered chat provider adapters against current official API contracts, supported auth, model IDs, streaming and error handling.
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
- [x] Add transactional reservation/refund regression tests, including concurrent reservations, failed-request rollback and UTC-day behavior; exact-head Python suite passed (889 tests).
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
- [ ] Confirm Wispbyte AI Pass renewal before the current pass expires.

## Priority 6 — legal, licensing and public release

- [ ] Keep PR #112 as a draft until the operator supplies a privacy contact, jurisdiction, data-location details, provider/subprocessor inventory, retention schedule and deletion process.
- [ ] Review third-party image, font, icon, emoji, GIF and source-code licenses; preserve attribution and required notices.
- [ ] Obtain jurisdiction-appropriate legal review of Privacy Notice, Terms, cookies/analytics and age policy.
- [ ] Preserve the public maintainer alias `xykel`; do not publish private identity or personal contact details.
- [x] Apache-2.0 license file and package metadata are present for repository code.
- [ ] Review third-party asset/dependency licensing and confirm ownership/compatibility before treating the entire bundled distribution as cleared.

## Open pull requests at this checkpoint

| PR | State | Required action |
|---|---|---|
| #112 — legal/privacy readiness baseline | Open, draft | Latest head `5407876`: Python (882), TypeScript and Docker passed; CodeQL is still running. Intentionally blocked on verified operator/jurisdiction/contact/subprocessor facts and qualified legal review. |
| #113 — worker-runtime dependency update | Open | Two dev-only updates (`@cloudflare/workers-types`, TypeScript); exact-head tests, Docker and CodeQL passed. |
| #117 — stale action v11 update | Open | Upgraded to v11.0.0 and pinned to verified full SHA `4391f3d`; exact-head Python, TypeScript, Docker and CodeQL passed. |
| #118 — upload-artifact v7.0.2 update | Open | Pinned SHA matches the official v7.0.2 tag; exact-head validate-and-package, tests, Docker and CodeQL passed. |
| #119 — transactional media quotas and provider discovery | Open | Latest head `2d1c15a`: Python (890), TypeScript and Docker passed; CodeQL is still running. CodeRabbit review skipped. |

## Release gate

- [ ] All code changes are on reviewed PR branches; never push directly to `main`.
- [x] Python (890), TypeScript and Docker pass on PR #119 head `2d1c15a`; CodeQL passed on the immediately preceding code head and is rerunning after canonical-link updates. Rerun after any subsequent code change.
- [ ] Dependency/security integration scans (SonarQube, GitGuardian, Snyk and CodeRabbit review) are operational and clean.
- [ ] Owner-controlled Discord, OAuth, provider, media, quota, dashboard and recovery acceptance passes.
- [ ] Production-impacting merge/restart is explicitly approved; Wispbyte auto-deploy is understood.
- [ ] After release, verify deployed SHA and health using deployment metadata and safe health endpoints.
- [ ] Publish release notes and update this checklist with evidence, not assumptions.

## Safety boundaries

- Wispbyte is the only production host.
- Never expose secrets, tokens, private keys, database contents or server addresses.
- Never rotate `MASTER_KEY`, change the production database path, or run restore operations against production without a separately reviewed recovery plan and explicit approval.
- Provider discovery does not prove free billing, availability or production readiness.
- A green CI run or running process does not prove live provider/media/OAuth behavior.

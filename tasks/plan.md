# AshenAI — active engineering and release checklist

**Snapshot:** 25 December 2026  
**Repository:** `resheeruu/AshenAI`  
**Production host:** Wispbyte only  
**Current main:** `34b685919999c787b7847578d06f35efaa7a006f`

This is the single active checklist. Historical phase plans, old test totals and prior release snapshots remain in Git history and dated audit reports; they are not current acceptance evidence.

## Completed and merged

- [x] PR #58 — Usage Insights summary, metric normalization, accessible quota progress and responsive provider table.
- [x] PR #59 — safe My Servers rendering, trusted Discord CDN icons, defensive member counts and sanitized states.
- [x] PR #60 — permission-checked Question of the Day text-channel selector and saved-selection restore.
- [x] PR #61 — static website image accessibility contracts.
- [x] PR #62 — fixed Great Sage Deepgram Flux Cliff voice, speed `0.65`, expressivity `0` and loudness normalization.
- [x] PR #63 — release checkpoint and roadmap reconciliation.
- [x] PR #64 — real seven-day Discord bot request metric; bot analytics and dashboard Playground/Template Studio analytics are explicitly distinguished.
- [x] PR #67 — repository hygiene, website public-staging allowlist, and single-host Docker website packaging correction.
- [x] PR #68 — documentation-only checkpoint synchronization after PR #67.
- [x] Current implementation uses the in-process Python provider gateway; no Bifrost/Render sidecar is required for the active Wispbyte path.
- [x] Website and dashboard source are bundled in this repository and staged locally by `core/site_runtime.py`.
- [x] Video generation is out of scope. Great Sage remains one fixed masculine voice; no voice picker.

## Current delivery snapshot — 25 December 2026

This section supersedes the older PR #73 and deployment snapshots below. Historical notes remain for provenance and are not current release evidence.

- **PR #81 — native gateway / Bifrost removal:** open, not merged, base `main`, head `d969febc2ef29a997c98b7acecb2baaf0f0f71d7`. Exact-head Python tests, TypeScript checks and Docker build passed. CodeQL was still running at the latest check; the legacy Cloudflare Workers build check completed successfully. The PR includes the provider-platform work previously proposed in PR #80, with Bifrost removed.
- **PR #82 — dashboard/server authorization tests:** draft, stacked on PR #81. It covers fresh Discord Manage Server authorization, bot membership, CSRF-protected guild writes and safe template-role permissions. TypeScript checks passed; Python, Docker and CodeQL were running after correcting one test-only missing import. Do not treat it as green until the corrected exact head completes.
- **Website PR #5:** open, not merged, targeting the existing website sync branch. Website validation and Docker smoke test passed. It removes the Bifrost provider UI from the website mirror.
- **PR #80:** older provider-platform proposal containing Bifrost. PR #81 supersedes it; do not merge #80 independently.
- **PRs #76–#79:** remain separate open work and require overlap/diff review before any integration. PR #78 legal copy is a readiness draft, not legal approval; owner identity, privacy contact, subprocessors, retention schedule and transfer safeguards remain unresolved.
- **Production:** no Wispbyte deployed SHA or successful deployment state has been verified in this session. No authenticated dashboard, real provider-key, Discord media, restart-persistence or backup/restore acceptance is claimed. Vercel is not a production target.

## Phased implementation plan

### Phase 0 — stabilize the provider foundation
- [ ] Complete exact-head CI and review for PR #81.
- [ ] Reconcile the website mirror PR #5 with the canonical website source.
- [ ] Confirm PR #80 is superseded and review PR #79 for provider-logo work already present in #81.
- [ ] Keep the native in-process gateway, personal BYOK isolation, encrypted credentials, quotas, retries, circuit breakers and failover. Do not restore Bifrost or LocalAI.

### Phase 1 — dashboard and server-management security
- [ ] Complete PR #82 exact-head tests for OAuth guild authorization, bot membership, CSRF and template structure permission boundaries.
- [ ] Expand account-isolation tests across provider keys, media credentials, templates, marketplace actions and server settings.
- [ ] Verify session expiry, OAuth state single-use/expiry, CSRF rejection, permission-denied behavior and safe error responses.
- [ ] Keep all tests offline and deterministic; use owner-controlled accounts only for live acceptance.

### Phase 2 — Template Studio and server-management reliability
- [ ] Add regression tests for template preview, explicit apply confirmation, partial-installation recovery and rollback.
- [ ] Verify snapshots preserve pre-existing guild settings, lore, channel personas and only resources created by the installation.
- [ ] Verify role/channel permission checks, cross-guild isolation, ownership, optimistic version conflicts and failed Discord API operations.
- [ ] Verify AI suggestions use only the signed-in user's saved provider credentials and require explicit selective approval before applying.

### Phase 3 — provider platform and usage integrity
- [ ] Verify every Chat, Imagine and Great Sage provider has an accurate service-scoped capability, native adapter state and branding fallback.
- [ ] Test per-user credential add/test/rotate/disable/delete, encrypted storage, key isolation and fail-closed behavior.
- [ ] Test Free/Paid model allowlists, provider-reported billing/quota evidence, retries, circuit breakers and ambiguous billable failures.
- [ ] Keep the global OpenRouter route Discord-only; dashboard inference must use the signed-in user's own credentials.

### Phase 4 — Discord feature quality
- [ ] Audit slash-command registration, setup flows, permissions, cooldowns, interaction timeouts and private error handling.
- [ ] Verify moderation and server-configuration commands are permission-gated and have safe audit behavior.
- [ ] Verify Great Sage remains the fixed Deepgram Flux Cliff voice; no voice picker or LocalAI fallback.
- [ ] Run real /imagine and /speak tests only with owner-controlled provider credentials and inspect the actual Discord attachments.

### Phase 5 — website and dashboard polish
- [ ] Reconcile all website source changes and provider logos against the canonical repository before syncing the mirror.
- [ ] Complete mobile-width, keyboard, focus, contrast, reduced-motion, accessible-name and no-JavaScript fallback checks.
- [ ] Verify Marketplace, Template Studio, My Servers, server settings, provider setup and Usage Insights end to end.
- [ ] Keep dashboard OAuth and all dashboard AI calls same-host; no Vercel or external production deployment.

### Phase 6 — reliability, operations and release
- [ ] Verify structured logs and health/readiness indicators without exposing secrets or user message content.
- [ ] Test SQLite migrations, restart persistence and backup/restore against an isolated database copy.
- [ ] Confirm Wispbyte deployed SHA and successful deployment using read-only deployment metadata before describing production as current.
- [ ] Review CodeQL findings, dependencies, asset licenses/provenance and legal placeholders.
- [ ] Retire legacy Cloudflare Workers/D1/KV only after callback traffic, consumers and credential migration/revocation are proven and the owner approves.

## Current acceptance gates

- [ ] PR #81 exact-head CodeQL completes successfully.
- [ ] PR #82 corrected exact-head Python tests, Docker build and CodeQL complete successfully.
- [ ] Website PR #5 is reconciled and validated against canonical website source.
- [ ] Owner-controlled Discord OAuth and dashboard account-isolation journeys pass.
- [ ] Owner-controlled provider-key tests, image generation and Great Sage audio listening acceptance pass.
- [ ] Wispbyte deployed SHA, restart persistence and isolated backup/restore are verified.
- [ ] Legal and privacy readiness items are reviewed by the owner; no placeholder details or legal claims are invented.

## Legacy infrastructure retirement — do not delete yet

- [ ] Inventory the deployed legacy Cloudflare Workers, callback traffic, D1/KV records and any external consumers.
- [ ] Confirm all OAuth users and credentials have a safe migration/revocation path before retiring the Worker or its D1/KV resources.
- [ ] Only after owner-approved migration and a verified Wispbyte-only callback path, remove the legacy Worker deployment workflow/configuration and then retire the Cloudflare resources.
- [ ] `worker_gateway.ts`, `wrangler.toml`, `gateway_oauth.py` and the D1 migration are intentionally retained pending that review; they are not part of the active Wispbyte runtime.

## Repository hygiene

- [x] Remove unused website ZIP exports while retaining `website/ashenai-assets.zip`, which is required by Docker, CI and Discord emoji extraction.
- [x] Keep the bundled website source in the Docker context because `SINGLE_HOST_MODE=1` requires it; exclude design drafts/docs and assert the required pages during image build.
- [x] Add tests that prevent README/reference/prototype pages from entering the public site staging allowlist.
- [x] Align Great Sage voice configuration, docs and speech normalization at `0.65`.
- [x] Replace duplicated/stale task snapshots with this active checklist.
- [ ] Prune merged and superseded Git branches after verifying their PR merge state; retain `main` and any genuinely unmerged work until reviewed.
- [ ] Review old root-level historical audit reports and keep their historical/superseded labels intact.

## Production safety rules

- Wispbyte is the only production host. Do not deploy to Vercel, Cloudflare Pages/Workers, Render or another host.
- Merging a release-ready PR triggers Wispbyte's configured automatic deployment/restart. Do not separately invoke manual deploy/restart without explicit approval.
- Never alter the production database path or data, rotate `MASTER_KEY`, or expose secrets.
- Do not inspect or share Wispbyte console output.
- Do not claim live provider behavior from offline tests or public HTTP 200 checks.

## Current release activity — 25 December 2026

- [x] PR #81 — remove Bifrost and retain the native AshenAI provider gateway; merged as `eda9e48700ee4911fefd99ea75f3622ebde8aa0e` after exact-head Python (794 tests), TypeScript, Docker build and CodeQL passed; Wispbyte deployment succeeded.
- [ ] Verify Wispbyte's automatic deployment reaches the merge SHA and perform read-only post-deployment checks. Do not read console output or restart the free server.
- [ ] Rebase the Discord reply-rating acknowledgement fix on the new main and run exact-head CI before merge.
- [ ] Complete controlled Discord test-guild acceptance for rating buttons and all persistent reply controls.
- [ ] Reconcile remaining open PRs individually; merge only after base/head reconciliation, exact-head checks and security/privacy/rollback review. PR #80 is superseded by #81; PR #79 overlaps provider-logo work and needs a clean diff check.
- [ ] Continue the phase roadmap through dashboard authorization, templates, moderation, backups, privacy, website, supply chain, operations and release acceptance.

### Discord rating fix acceptance
- [x] Defer Good/Bad callbacks before SQLite rating persistence.
- [x] Send success, missing metadata and database errors as ephemeral follow-ups.
- [x] Regression tests assert acknowledgement order and safe failure behavior.
- [ ] Exact-head Python, TypeScript, CodeQL and Docker checks.
- [ ] Manual test-guild verification, including persistent controls after restart.


## Active phase — dashboard authorization and Template Studio recovery (25 December 2026)

- [x] Rebase PR #82's six-file implementation onto current main after releases #81 and #88.
- [x] Cover current Discord guild membership/Manage Server authorization, malformed IDs, bot membership and CSRF checks.
- [x] Harden snapshot recovery after a newly created Discord resource cannot be deleted and its first snapshot write fails.
- [x] Show created resource IDs and require manual cleanup when rollback state cannot be durably saved.
- [x] Add `docs/TEMPLATE_INSTALLATION_SAFETY.md` and documentation regression coverage.
- [ ] Exact-head Python, TypeScript/dashboard syntax, CodeQL and Docker checks.
- [ ] Owner-controlled test-guild acceptance for permissions, installation, rollback and failure recovery.

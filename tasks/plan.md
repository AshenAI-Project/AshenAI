# AshenAI — active engineering and release checklist

**Snapshot:** 21 December 2026  
**Repository:** `resheeruu/AshenAI`  
**Production host:** Wispbyte only  
**Current main:** `67bd2c12914904a449a8ae9768d812507afebdee`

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

## Current delivery snapshot — 21 December 2026

This section supersedes the older PR #73 and deployment snapshots below. Historical notes remain for provenance and are not current release evidence.

- **PR #81 — native gateway / Bifrost removal:** open, not merged, base `main`, head `1e6c69b158fb87a40a8abaac19456bc1490c9f9e`. Exact-head Python tests, TypeScript checks, Docker build, CodeQL and the connected legacy Workers build all passed. Vercel's separate status was blocked by an account build-rate limit, not a source compilation error. PR #81 carries the native provider platform from #80 with Bifrost removed.
- **PR #82 — dashboard/server security and template recovery:** draft, stacked on #81, head `debe68034ef2ee744ab1e1357d14e4b0ed1acd46`. 813 Python tests, TypeScript, Docker, CodeQL and Workers checks passed. Includes Discord guild authorization/CSRF coverage, safe template permissions, preview/apply/rollback tests, a rollback snapshot persistence fix, and personal-key/Free-mode suggestion tests.
- **PR #83 — provider logo fallback:** draft, stacked on #81, head `257bb9cea4b583df69fae550ba5262a81055c0ed`. 795 Python tests, TypeScript, Docker, CodeQL and Workers checks passed. Uses the shared provider icon registry with accessible alt text and safe image-loading defaults.
- **PR #84 — Discord moderation core:** draft, stacked on #81, head `00774be2b9f197003d3dd446b47b36b05c46e30c`. 809 Python tests, TypeScript, Docker, CodeQL and Workers checks passed. Adds ten manual moderation commands and persistent guild-scoped case history; privacy/retention review and live owner-server acceptance remain release gates.
- **PR #76 — website accessibility/responsive slice:** open draft; its corrected exact-head Python, TypeScript, Docker, CodeQL and Workers checks passed. It overlaps PR #82 in `template-studio.html` in separate areas and must be combined/rechecked during integration.
- **PR #77 — provider-intelligence workflow fallback:** open draft; its exact-head validation passed. It is a workflow-only change and is independent of the provider/UI work.
- **PR #78 — legal readiness:** open draft, not legal approval. It overlaps README and website contract tests; owner identity, privacy contact, subprocessors, retention schedule and transfer safeguards remain unresolved.
- **PR #79:** original one-line provider-logo fallback is superseded by tested PR #83; do not merge independently.
- **PR #80:** older provider-platform proposal containing Bifrost. PR #81 supersedes it; do not merge #80 independently.
- **Website PR #5:** open, not merged, targeting the existing website sync branch. Website validation and Docker smoke test passed. Its separate Cloudflare Workers preview build failed because the configured `wrangler preview` command has no `previews` block; no Cloudflare deployment was attempted.
- **Production:** no Wispbyte deployed SHA or successful deployment state has been verified in this session. No authenticated dashboard, real provider-key, live Discord moderation/media, restart-persistence or backup/restore acceptance is claimed. Vercel and Cloudflare are not production targets.

## Phased implementation plan

### Phase 0 — stabilize the provider foundation
- [x] PR #81 exact-head CI is green; merge/review remains owner-controlled.
- [ ] Complete exact-head CI and review for PR #81.
- [ ] Reconcile the website mirror PR #5 with the canonical website source.
- [ ] Confirm PR #80 is superseded and review PR #79 for provider-logo work already present in #81.
- [ ] Keep the native in-process gateway, personal BYOK isolation, encrypted credentials, quotas, retries, circuit breakers and failover. Do not restore Bifrost or LocalAI.

### Phase 1 — dashboard and server-management security
- [x] PR #82 guild authorization, CSRF, bot-membership and account-boundary regression coverage is implemented and green.
- [ ] Complete PR #82 exact-head tests for OAuth guild authorization, bot membership, CSRF and template structure permission boundaries.
- [ ] Expand account-isolation tests across provider keys, media credentials, templates, marketplace actions and server settings.
- [ ] Verify session expiry, OAuth state single-use/expiry, CSRF rejection, permission-denied behavior and safe error responses.
- [ ] Keep all tests offline and deterministic; use owner-controlled accounts only for live acceptance.

### Phase 2 — Template Studio and server-management reliability
- [x] PR #82 preview/apply/rollback coverage and rollback snapshot recovery fix are implemented and green.
- [ ] Add regression tests for template preview, explicit apply confirmation, partial-installation recovery and rollback.
- [ ] Verify snapshots preserve pre-existing guild settings, lore, channel personas and only resources created by the installation.
- [ ] Verify role/channel permission checks, cross-guild isolation, ownership, optimistic version conflicts and failed Discord API operations.
- [ ] Verify AI suggestions use only the signed-in user's saved provider credentials and require explicit selective approval before applying.

### Phase 3 — provider platform and usage integrity
- [x] PR #83 shared provider-logo fallback and safe image loading are implemented and green.
- [ ] Verify every Chat, Imagine and Great Sage provider has an accurate service-scoped capability, native adapter state and branding fallback.
- [ ] Test per-user credential add/test/rotate/disable/delete, encrypted storage, key isolation and fail-closed behavior.
- [ ] Test Free/Paid model allowlists, provider-reported billing/quota evidence, retries, circuit breakers and ambiguous billable failures.
- [ ] Keep the global OpenRouter route Discord-only; dashboard inference must use the signed-in user's own credentials.

### Phase 4 — Discord feature quality
- [x] PR #84 manual moderation commands, case history and documentation are implemented and green; live acceptance and retention review remain.
- [ ] Audit slash-command registration, setup flows, permissions, cooldowns, interaction timeouts and private error handling.
- [ ] Verify moderation and server-configuration commands are permission-gated and have safe audit behavior.
- [ ] Verify Great Sage remains the fixed Deepgram Flux Cliff voice; no voice picker or LocalAI fallback.
- [ ] Run real /imagine and /speak tests only with owner-controlled provider credentials and inspect the actual Discord attachments.

### Phase 5 — website and dashboard polish
- [x] PR #76 accessibility/responsive slice is implemented and green; combine with PR #82 and revalidate the shared template-studio page.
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

## Active phase — moderation privacy and retention (25 December 2026)

- [x] Rebase manual moderation foundation onto current main.
- [x] Keep case history guild-scoped and permission-gated.
- [x] Add configurable finite retention: 90-day default, bounded to 1–3,650 days.
- [x] Export associated moderation cases with other participant identity masked.
- [x] On confirmed data deletion, anonymize affected case participants and clear reason/metadata while retaining limited guild/action/time context.
- [x] Update public Privacy Notice and moderation runbook.
- [ ] Exact-head CI: Python, TypeScript/dashboard syntax, CodeQL and Docker.
- [ ] Owner-controlled test guild acceptance.
- [ ] Owner legal review of actual retention setting and legal notice before public launch.


## Active phase — dashboard authorization and Template Studio recovery (25 December 2026)

- [x] Rebase PR #82's implementation onto current main after releases #81, #88 and #90.
- [x] Cover current Discord guild membership/Manage Server authorization, malformed IDs, bot membership and CSRF checks.
- [x] Harden snapshot recovery after a newly created Discord resource cannot be deleted and its first snapshot write fails.
- [x] Show created resource IDs and require manual cleanup when rollback state cannot be durably saved.
- [x] Add `docs/TEMPLATE_INSTALLATION_SAFETY.md` and documentation regression coverage.
- [ ] Exact-head Python, TypeScript/dashboard syntax, CodeQL and Docker checks.
- [ ] Owner-controlled test-guild acceptance for permissions, installation, rollback and failure recovery.

# AshenAI implementation plan

**Status snapshot:** 2026-12-19  
**Repository:** `resheeruu/AshenAI`  
**Runtime:** Python Discord bot + SQLite, same-host website/dashboard/OAuth, and the built-in AshenAI AI gateway.

This file tracks current work. Historical phase reports and old test counts are not release evidence; use current source, CI and the deployment runbook.

**Checklist note:** Older unchecked items below are retained as historical snapshots and may be superseded or duplicated. Use the final “Current checkpoint — 19 December 2026” section as the authoritative active acceptance checklist; do not treat older duplicate checkboxes as current release gates.

## Completed product work

- [x] Ember-branded OAuth callback page and TypeScript tests.
- [x] Optional starter route and routing modules; remains disabled by default pending owner/provider-terms approval.
- [x] Chat splitter, persistent response buttons, model autocomplete, regenerate/stop controls, export and feedback/status features.
- [x] Website landing-page and brand assets integrated; legal placeholders remain intentionally unfilled pending owner review.
- [x] Bundled website staging now has regression coverage for allowlisted assets, fingerprint refresh, last-known-good recovery and private-file exclusion.
- [x] Image generation via optional Cloudflare Workers AI FLUX.1 Schnell configuration.
- [x] Text-to-speech via Deepgram Flux Cliff (flux-cliff-en); one fixed masculine Great Sage voice.
- [x] Discord asset extraction, upload reconciliation and Unicode fallbacks.
- [x] Reminder scheduler wired into bot startup and shutdown; persistent SQLite storage.
- [x] OAuth Worker PKCE, D1 credential storage, encrypted key retrieval, bot-to-Worker authorization and remote credential deletion.
- [x] Dashboard provider/template/guild writes require per-session CSRF validation; Discord OAuth refresh-token rotation is serialized and re-reads current session state to avoid concurrent refresh races.
- [x] CI coverage for Python, Worker typecheck/tests and bundled Discord asset extraction.
- [x] Worker production releases changed to manual-only; D1 schema preflight added before manual deployment.

## Built-in AshenAI AI gateway — replacement implementation

### Architecture
- [x] Direct provider adapters run inside the AshenAI Python process; no external gateway host or sidecar is needed.
- [x] Chat and dashboard requests use direct provider URLs. Discord uses the caller's selected personal credential except for explicitly designated operator-global free routes; dashboard inference is personal-key-only.
- [x] Per-credential health tracking uses one-way fingerprints; raw API keys and fingerprints are never exposed in health responses or logs.
- [x] Circuit cooldowns isolate invalid, exhausted, rate-limited and temporarily unavailable credentials.
- [x] Bounded model fallback, provider-safe errors and in-process gateway health are wired into API readiness and bot status.
- [x] Operator-global Discord free routing is permanently free-only, isolated from personal BYOK, and protected by persistent daily request/token caps plus a dedicated concurrency gate.
- [x] Add regression coverage for the shared-route concurrency ceiling and server-scoped global-free request attribution.
- [x] Owner controls persist request/token cap changes; status exposes current shared-route usage and limits.
- [x] Same-host Wispbyte deployment docs no longer require a separate gateway process or virtual keys.
- [x] Add offline regression coverage for personal/shared image and voice routing, fail-closed personal-key errors, shared quota/refund behavior (including UTC-midnight-safe refunds), media key reset, and key rotation.
- [ ] Complete live image/voice provider delivery smoke tests and restart-persistence verification.
- [x] Add encrypted multi-key-per-provider setup and user-facing `/keys` controls for adding backups, promoting a primary key and removing retired credentials.
- [x] Verify provider failover and recovery with controlled mock failures and regression tests.
- [ ] Verify provider failover and recovery with live provider smoke tests.
- [ ] Deploy to Wispbyte and verify health/readiness, Discord chat, dashboard, image generation, Great Sage TTS and restart persistence.

The gateway is an AshenAI subsystem, not a separately branded product. It must preserve per-user key isolation, keep the existing global fallback policy explicit, and never retry a non-idempotent request in a way that could duplicate a paid operation.

## Live infrastructure checkpoint — 2026-12-17

- [x] Confirmed the dashboard Pages deployment and public unauthenticated transport smoke tests are recorded in the companion website repository's `DASHBOARD_STATUS.md`.
- [x] Confirmed Cloudflare Worker `ashenai-dashboard-api-proxy` has its `DASHBOARD_RELAY` Durable Object binding and `TUNNEL_UPDATE_SECRET` secret binding.
- [x] Confirmed Cloudflare Worker `ashenai` is deployed with `DB_D1` and `KV_NAMESPACE`; queried D1 and verified `users`, `user_keys`, and `oauth_tickets` tables exist.
- [x] Legacy Cloudflare OAuth Worker inventory checked: `ashenai` and `ashenai-oauth-gateway` expose the expected secret binding names (`OAUTH_SECRET`, `MASTER_KEY_B64`, `GATEWAY_AUTH_SECRET`). Secret values are not readable through the API, so value pairing was not asserted. The active dashboard OAuth path uses the same-host loopback gateway, not these Workers.
- [ ] Confirm Wispbyte is running the latest backend `main` commit. Public health/readiness are good, but the live deployed commit SHA was not exposed or verified. Restart/deploy only after explicit owner approval.
- [ ] Re-run authenticated Discord dashboard acceptance tests after the latest Wispbyte deployment; existing public transport smoke tests do not cover signed-in mutations.

## Current release gates

These are operational checks, not claims that the integrations have already been verified live.

- [x] Inventory legacy Cloudflare Worker secret bindings. Names are present, but secret values cannot be read and pairing with Wispbyte secrets was not verified; the current same-host OAuth path does not depend on these Worker secrets.
- [x] Read-only Cloudflare D1 inspection confirmed the legacy OAuth database has `users`, `user_keys`, and `oauth_tickets` with the expected columns and expiry index. The active same-host OAuth path uses local SQLite; no D1 mutation was performed.
- [x] Replace placeholder OAuth protocol assertions with executable tests for the current Python OAuth endpoints, PKCE state binding, replay rejection, bearer authentication, encrypted credential persistence, scoped key retrieval/deletion and allowed HTTP methods.
- [ ] Complete a test-account OpenRouter OAuth cycle: start, callback, key retrieval, chat use and remote deletion.
- [ ] Verify Discord application emoji upload and permissions with the live bot.
- [ ] Test `/imagine` and `/speak` against configured provider credentials and confirm Discord attachment delivery.
- [ ] Verify bot restart persistence for reminders, user keys, profiles and notes on the actual hosting volume.
- [ ] Verify website pages, mobile layout, legal links and production domain independently of bot CI.
- [ ] Confirm Docker image tag and production host restart procedure before a bot release.

## End-to-end product polish — 18 December 2026

- [x] Recheck current `main`, the PR #43 branch, the public site, dashboard routes, repository docs and deployed legacy Worker inventory.
- [x] Fix the Discord starter consent UI so a disabled/unconfigured starter backend cannot record consent or claim to be enabled.
- [x] Disable the starter consent control while the backend is unavailable and re-check availability when clicked.
- [x] Change the starter fallback button to open the general provider setup flow rather than silently assuming OpenRouter.
- [x] Correct public homepage, provider guide, commands, privacy and terms copy to distinguish the disabled optional starter backend from the limited Discord-only OpenRouter free fallback.
- [x] Document `/aimode` Free/Paid behavior and the no-paid-fallback rule in the public command reference.
- [x] Add verified Chutes and Z.ai Mono marks to the dashboard provider registry; keep SiliconFlow and LLM7 on the explicit text fallback because the pinned package has no matching marks.
- [x] Correct dashboard provider copy so it no longer implies Bifrost virtual-key integration is already available; full user-owned Bifrost support remains a separate unimplemented security-reviewed feature.
- [x] Run the complete GitHub Actions test suite and Docker build for this branch; latest head `9cca9eca862868f2b9e5b0bd681e90c71816c19f` passed Tests (`50237004926`) and Docker (`50237004870`). Python unit tests, Discord asset validation, website checks, TypeScript typecheck/test harness and dashboard JS syntax all passed. The Vercel status remains a separate account daily deployment quota failure, not an application test/build failure.
- [ ] Reconcile PR #43's historical base metadata/diff discrepancy before any merge.
- [ ] Design and implement the requested user-owned Bifrost connection as a separate optional dashboard gateway, with SSRF/DNS-rebinding defenses, encrypted per-user virtual keys, Free/Paid policy enforcement and isolated tests. Do not reuse the hundreds-of-commits-behind shared-gateway branch wholesale.
- [ ] Complete authenticated Discord OAuth, provider key, Template Studio, Marketplace, My Servers, Playground and server-install browser acceptance with owner-controlled test data.
- [ ] Verify live image generation and Great Sage voice delivery with configured provider credentials.
- [x] Recheck the production website listener: the root and status page now serve AshenAI again instead of the Wispbyte holding page.
- [ ] Confirm Wispbyte Console/Startup state, deployed commit SHA and restart persistence through the client panel; no Wispbyte MCP connection is currently available in this ChatGPT session.
- [x] Corrected the public product-policy copy in the merged source. Live confirmation remains pending the queued Wispbyte deployment and a read-only post-deploy check.
- [ ] Verify Wispbyte deployment SHA, restart persistence and storage behavior after explicit release approval.
- [ ] Review legacy Cloudflare Workers and observability configuration before any cleanup or production deployment.
- [ ] Reconcile public product copy after source changes are merged and deployed; do not claim live website updates from branch-only changes.

See `docs/END_TO_END_REVIEW_2026-12-18.md` for evidence and limitations.

## Decisions and constraints

- Image generation and TTS are in scope; video generation is explicitly out of scope.
- TTS must keep one consistent masculine Great Sage-style voice; no rotating voice catalog.
- Starter/shared pooled provider access remains disabled until provider terms and owner approval are confirmed.
- Do not fill privacy/terms legal placeholders with invented dates or legal claims.
- A green CI run does not prove live Discord, Cloudflare secrets, OpenRouter registration, provider credentials or persistent storage.
- Normal pushes to `main` must not deploy the OAuth Worker. Use the manual production workflow only after its D1 preflight and release checks pass.

## Source of truth

- `README.md` — user-facing feature inventory and setup.
- `DEPLOYMENT_INSTRUCTIONS.md` — environment, secrets, migration and release procedure.
- `tasks/todo.md` — detailed historical implementation checklist and remaining owner approvals.


## Community Builder implementation — source implementation complete (2026-12-16)

### Completed source slices
- [x] Strict version-1 declarative template schema and validator; no executable fields or embedded provider credentials.
- [x] Additive SQLite private-template storage and indexes.
- [x] Authenticated private template CRUD with CSRF on mutations.
- [x] Marketplace and Studio pages, including the readymade Discord-template importer, mirrored to the authoritative `ashenai-website` Pages repository.
- [x] OAuth `guilds` scope, encrypted short-lived Discord access-token storage and live manageable-guild discovery.
- [x] Per-request Discord permission revalidation for server operations.
- [x] Personal provider add/test/save/delete endpoints using AES-GCM vault storage.
- [x] Separate dashboard runtime: personal BYOK only; no shared-key fallback or external gateway credential is required.
- [x] Personal-key-only Playground and AI template suggestion endpoint.
- [x] Existing server settings API for personality, lore, allowed channel, Key Guard, auto-thread, server provider policy and validated per-channel personas.
- [x] My Servers settings UI for listing text channels and adding, editing or removing channel-specific AI personas.
- [x] Safe Discord structure planning and installation for missing roles, categories, text channels and voice channels.
- [x] Preview is read-only; confirmation is required before installation. Bot permissions are rechecked at install time.
- [x] Per-resource creation IDs are persisted to installation snapshots; partial failures are marked for rollback; rollback removes only resources created by that installation.
- [x] Public Discord guild-template import via the documented Discord API. Import accepts a direct `discord.new`/Discord template URL or code, maps supported roles/channels/categories, strips elevated role permissions, and warns about unsupported channel types.
- [x] Community submission queue and owner-only approve/reject workflow. Submitted templates remain private until approval; edits invalidate pending submissions; published templates cannot be modified in place.
- [x] Template version snapshots, changelog notes, history listing and restore-as-new-version; existing templates are seeded with their current version during migration.
- [x] Owner review page and Studio submission controls mirrored into the Pages repository.
- [x] Provider isolation, template validation, read-only preview, import conversion, publishing and API authorization tests.

### Intentional boundaries and remaining release gates
- [x] Xenon and DiscordTemplates.me detail-page import adapters. Xenon detail URLs resolve their public Discord template code; DiscordTemplates.me detail pages are fetched only from the fixed allowlisted host and parsed for their official `discord.new` link. No arbitrary URL fetching or undocumented APIs are used.
- [x] External gallery discovery is an intentional product boundary: the marketplace links to Xenon and DiscordTemplates.me, while safe allowlisted detail-page adapters import a chosen public Discord template. Native gallery-index scraping/search is not part of the supported implementation; no undocumented APIs or broad third-party scraping are used.
- [x] Remix/duplicate attribution and creator-facing update notifications; source attribution is preserved and the original creator receives an in-dashboard notification.
- [x] Marketplace favorites, 1–5 star ratings, editable written reviews, and report submission with owner-only dismiss/hide moderation.
- [x] AI template suggestions now expose changed top-level sections and let users select exactly which sections to apply; unselected sections and concurrent editor changes are preserved.
- [x] My Servers exposes all currently persisted server-wide controls: response-channel restriction, Key Guard, auto-thread, QOTD scheduling, server AI provider/model and fallback policy, personality, system instructions, lore and per-channel personas. The UI uses the existing scheduler's QOTD channel setting; no unsupported catch-up toggle is exposed.
- [x] Improve the channel-persona editor with local live previews, editable per-channel cards, and optional prompt starter presets.
- [ ] Full live Discord OAuth, guild permission, provider and Playground browser verification.
- [ ] Production rollout after explicit owner approval.

### Verification
- [x] GitHub Actions Tests workflow passed on commit `b0cac15d60a59b25c1907119927d0b48ba8cbc4c`.
- [x] Docker image build passed on the same commit.
- [x] Earlier test checkpoints passed after adding read-only preview, Discord import conversion, publishing routes and moderation tests.
- [x] Backend Tests workflow passed on `b1aafab870e306794e2c39d964095a0fc367a75c` (run `49849577902`).
- [x] Docker image build/push passed on `b1aafab870e306794e2c39d964095a0fc367a75c` (run `49849578132`).
- [x] Website checks and Pages deployment succeeded for the feature implementation checkpoint `6f208aa177b43ea5c01c6e1b982a8f9182356794`; a subsequent no-op review-page allowlist experiment was reverted and its Pages deployment was queued for verification.
- [ ] Complete live Discord OAuth, guild permission, provider and Playground browser verification using an owner-controlled test account.
- [ ] Production rollout after explicit owner approval; the Wispbyte runtime has not been restarted by this work.


## Current end-to-end engineering baseline — 18 December 2026

The maintained phase-by-phase plan is now [docs/ASHENAI_END_TO_END_IMPLEMENTATION_ROADMAP.md](../docs/ASHENAI_END_TO_END_IMPLEMENTATION_ROADMAP.md). It supersedes older phase ordering where historical checklist entries conflict with current code.

- PR #46 was subsequently merged; its privacy export/deletion, shared media limits and revocation, Paid-mode model search, automatic provider discovery, startup import mapping, documentation and regression tests are now in main. PR #47 was closed as superseded.
- The earlier exact PR revision passed 671 Python tests plus the TypeScript Worker checks, dashboard JavaScript syntax checks and Docker build. Additional privacy SQLite integration tests, media-reset coverage, provider discovery escaping, dashboard signed-out UX and website/legal copy were added afterward; those newer commits require fresh exact-head CI before they can be called validated.
- The current discovery snapshot is refreshed on a six-hour schedule. The Discord setup action displays the cached snapshot; it does not synchronously scrape upstream providers. Discovery never auto-enables a provider or marks a model Free.
- The public website was rechecked: homepage, commands, privacy, terms, status, dashboard overview, Insights, Marketplace and Template Studio returned HTTP 200. Authenticated dashboard and Discord acceptance remain outstanding. The Providers page signed-out discovery error state is being corrected in source.
- Wispbyte MCP read-only deployment verification is currently blocked because the Wispbyte AI pass has expired. Do not infer the live deployed SHA from GitHub or public HTTP health.
- No production database path/data or MASTER_KEY changes are in scope. No production migration, Wispbyte restart or Cloudflare Worker deployment is authorized by this checklist.

### Immediate release gates

- [x] PR #46 passed exact-head Python/website/TypeScript/Docker checks before its approved merge.
- [ ] Review the SQLite-backed privacy lifecycle test and anonymized marketplace tombstones.
- [ ] Verify mediareset removes both legacy and managed credential rows.
- [ ] Complete authenticated Discord OAuth, BYOK, /imagine and Great Sage audio acceptance.
- [ ] Renew Wispbyte MCP access and verify the exact deployment SHA using read-only status/deploy history.
- [ ] Obtain explicit approval for the specific PR before merging to main.
## Continuous engineering status — 18 December 2026

- [x] Search automatic provider discovery in /setup by provider name, description and model ID; only native adapters are selectable, and unintegrated providers remain informational.
- [x] Correct Mistral API billing guidance: Mistral Free mode includes no API usage; require explicit Paid mode and API allowance/prepaid credits.
- [x] Add regression tests for discovery search, metadata escaping, privacy lifecycle, media quotas and credential revocation.
- [x] PR #46 was reconciled with main and merged; later dashboard polish is split into focused PRs #58–#61.
- [x] PR #46 exact-head Python, Worker, website and Docker checks passed before merge.
- [x] PR #47 was closed as superseded; its relevant remediation was included in PR #46.
- [ ] Renew Wispbyte MCP AI pass and verify the deployed commit/status through read-only deployment metadata; do not read console output.
- [ ] Complete authenticated Discord setup/provider/media tests and dashboard OAuth/provider/marketplace/server-management journeys.
- [ ] Perform isolated backup/restore and restart-persistence acceptance without modifying production DB location or MASTER_KEY.

Standing merge instruction (19 December 2026): squash-merge release-ready PRs after exact-head checks and review. A merge to main triggers Wispbyte's automatic pull/restart. Do not separately invoke manual deploy/restart actions without explicit approval.


- [x] Apply billing-aware model visibility consistently across Components V2 setup, legacy provider selection and OpenRouter key entry.
- [ ] Verify exact-head tests and Docker build after the billing-aware setup picker update.
## Additional audit fixes — 18 December 2026

- [x] Scrub original template JSON from guild installation rollback snapshots during user data deletion.
- [x] Make deleted marketplace template tombstones private so they do not appear as public marketplace entries.
- [x] Defer the `/deletedata` component interaction before multi-table cleanup and edit the original ephemeral response on completion.
- [x] Recheck live public provider-catalog API: HTTP 200, 27 providers / 81 model records; discovery-only policy and no automatic Free enrollment confirmed.
- [ ] Re-run exact-head CI for the newest privacy interaction change and docs.
- [ ] Verify Providers page rendered behavior in a real browser session; Firecrawl page scrape surfaced `Login required` despite public provider-catalog API returning 200.
- [ ] Complete authenticated dashboard and Discord acceptance tests after Wispbyte access is restored.
## Live and repository automation checkpoint — 18 December 2026

- [x] Reconnected Wispbyte MCP and verified production is running `main` at `61e77e6`; the test-only commit deploy/restart completed successfully.
- [x] Verified production process is running with resource headroom; did not read console output or expose internal connection details.
- [x] Confirmed required image and Deepgram voice environment variables are present without reading their values.
- [x] Added weekly grouped Dependabot updates for pip, npm and GitHub Actions.
- [x] Added CodeQL v4 scheduled and PR security analysis for Python and JavaScript/TypeScript using `security-extended` queries.
- [x] Fixed provider-intelligence bot PR workflow triggering by explicitly dispatching the safe Tests workflow for each generated discovery branch; no Docker publish dispatch.
- [ ] Await current exact-head CodeQL result and inspect all findings.
- [ ] Await current exact-head Python/TypeScript and Docker PR checks.
- [ ] Complete authenticated dashboard/OAuth, Discord media attachment and restart-persistence acceptance.
- [ ] Restore Daybreak Security access for a separate full security scan.
- [x] PR #46 was merged after exact-head validation and owner release approval; this earlier release-gated note is historical.
## Privacy deletion atomicity follow-up — 18 December 2026

- [x] Add `db.execute_transaction` using `BEGIN IMMEDIATE`, one commit on success, and rollback on any failure.
- [x] Move the complete local `/deletedata` cleanup into one transaction; use template subqueries so template cleanup and tombstoning share the same transaction snapshot.
- [x] Catch local transaction failures in the Discord confirmation and report incomplete deletion honestly.
- [x] Add SQLite rollback regression coverage.
- [ ] Verify the newest exact-head Python, TypeScript, Docker and CodeQL results before release.
## CodeQL remediation — 18 December 2026

- [x] Run the first CodeQL v4 scan on Python and JavaScript/TypeScript.
- [x] Investigate the one new high-severity finding: URL-driven OpenRouter OAuth initiation in website/dashboard/providers.js.
- [x] Remove automatic authorization from URL/session-storage intent; require an explicit user click to start OpenRouter OAuth.
- [x] Add a regression test for the explicit-click requirement.
- [x] Re-run CodeQL on the latest head; the check reports no new alerts in code changed by this pull request.
- [ ] Review any pre-existing CodeQL alerts on the default branch before release.
- [ ] Restore Daybreak Security access for independent defense-in-depth review.

## Current engineering status — 19 December 2026

This checkpoint supersedes older PR and deployment snapshots above.

- PR #58 merged: Usage Insights summary and analytics hardening, accessible quota indicators and responsive provider table.
- PR #60 merged: Question of the Day text-channel selector now populates from the permission-checked server channel list and restores the saved selection.
- PR #59 merged: My Servers now uses safe DOM rendering, Discord CDN-only HTTPS icons, validated member counts, encoded guild links and sanitized access/error states.
- PR #61 is open: static image accessibility contracts and roadmap/design documentation. The audited 29 website HTML files contain 17 static image tags; all have alt attributes and intrinsic dimensions, and non-decorative content images are lazy-loaded.
- PR #61 image-contract test head passed 723 Python tests, TypeScript checks/Worker tests and Docker build. A later docs-only commit requires fresh exact-head CI; CodeQL must also complete before merge. Vercel preview failures are external build-rate-limit errors and do not represent production status.
- Read-only Wispbyte deployment history showed the newest merged main commit queued for the next hourly deployment window; earlier commits were skipped because the newest commit superseded them. Do not claim the changes are live until read-only deployment history confirms the deployed SHA and success.
- Authenticated OAuth/dashboard/Discord journeys, live image generation, audible Great Sage playback, backup/restore and restart persistence remain release acceptance gates.
- Production remains Wispbyte-only. Do not change the production database path/data or MASTER_KEY, and do not read or share console output.

## Current checkpoint — 19 December 2026

- [x] PR #58 Usage Insights and dashboard analytics polish merged.
- [x] PR #59 My Servers safe rendering and sanitized access states merged.
- [x] PR #60 Question of the Day channel selector fix merged.
- [x] PR #61 static image accessibility contracts merged; exact-head Python, TypeScript, Docker and CodeQL checks passed.
- [x] PR #62 Great Sage voice pacing/loudness fix merged; exact-head 722 Python tests, TypeScript tests/typecheck, Docker build and CodeQL passed.
- [ ] Confirm the newest main SHA is successfully deployed on Wispbyte using read-only deployment history; it is currently queued.
- [ ] Perform an owner-controlled /speak listening test and verify the actual Discord attachment is audible, clear and paced correctly.
- [ ] Perform owner-controlled /imagine generation and inspect the returned Discord image attachment.
- [ ] Complete authenticated OAuth, dashboard provider-key, Template Studio, Marketplace, My Servers and server-settings acceptance.
- [ ] Verify restart persistence and backup/restore using an isolated data copy only.
- [ ] Re-run full security review after restoring independent security-scan access.

Production constraints: Wispbyte only; no Vercel/Cloudflare Pages/Workers/Render deployment. Never alter production DB location/data or MASTER_KEY, and do not inspect or expose console output.
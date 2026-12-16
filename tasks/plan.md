# AshenAI implementation plan

**Status snapshot:** 2026-12-17  
**Repository:** `resheeruu/AshenAI`  
**Runtime:** Python Discord bot + SQLite, Cloudflare OAuth Worker, static website, optional Bifrost gateway.

This file tracks current work. Historical phase reports and old test counts are not release evidence; use current source, CI and the deployment runbook.

## Completed product work

- [x] Ember-branded OAuth callback page and TypeScript tests.
- [x] Optional starter route and routing modules; remains disabled by default pending owner/provider-terms approval.
- [x] Chat splitter, persistent response buttons, model autocomplete, regenerate/stop controls, export and feedback/status features.
- [x] Website landing-page and brand assets integrated; legal placeholders remain intentionally unfilled pending owner review.
- [x] Image generation via optional Cloudflare Workers AI FLUX.1 Schnell configuration.
- [x] Text-to-speech via optional Deepgram Aura-2 Zeus; one fixed masculine Great Sage-style voice.
- [x] Discord asset extraction, upload reconciliation and Unicode fallbacks.
- [x] Reminder scheduler wired into bot startup and shutdown; persistent SQLite storage.
- [x] OAuth Worker PKCE, D1 credential storage, encrypted key retrieval, bot-to-Worker authorization and remote credential deletion.
- [x] CI coverage for Python, Worker typecheck/tests and bundled Discord asset extraction.
- [x] Worker production releases changed to manual-only; D1 schema preflight added before manual deployment.

## Bifrost gateway — integration complete, hosted rollout pending

### Implemented
- [x] Shared optional Bifrost gateway integration in `core/gateway.py`; direct-provider mode remains available when `BIFROST_URL` is empty.
- [x] Discord inference sends the runtime virtual key separately from the selected caller's provider key and uses direct-key passthrough; it does not rely on Bifrost's shared provider-key pool.
- [x] Dashboard inference uses a separate `DASHBOARD_BIFROST_VIRTUAL_KEY`; it fails closed if missing and never borrows the Discord virtual key or global OpenRouter key.
- [x] Dashboard BYOK remains isolated to the authenticated account's saved provider key.
- [x] Hardened `bifrost/config.json`: direct keys allowed, virtual-key enforcement enabled, content logging disabled, object-storage retention and per-request content overrides disabled, admin credentials and encryption/setup secrets referenced from environment.
- [x] Added a pinned `maximhq/bifrost:v2.9.1` Docker Compose service with persistent `/app/data`, loopback-default/private-interface configurable host binding, read-only mounted config and health check.
- [x] Added `bifrost/.env.example` and `bifrost/README.md` with deployment, secret, virtual-key and recovery instructions.
- [x] Added regression tests for Bifrost header separation, missing virtual-key fail-closed behavior, dashboard/runtime credential isolation and the Compose security contract.

### Required before production enablement
- [ ] Deploy Bifrost on a separate host/service with persistent storage; the Wispbyte Free bot container is not assumed to host Bifrost.
- [ ] Create separate `ashenai-runtime` and `ashenai-dashboard` virtual keys with provider/model allowlists and content logging disabled.
- [ ] Configure `BIFROST_URL`, `BIFROST_VIRTUAL_KEY` and `DASHBOARD_BIFROST_VIRTUAL_KEY` in the bot host secrets; never commit their values.
- [ ] Verify health, valid/invalid virtual-key rejection, streaming, provider errors, and two-user BYOK isolation against the hosted Bifrost service.
- [ ] Only then enable Bifrost mode by setting `BIFROST_URL`; keep direct mode as a recovery path.

Bifrost is a gateway, not a source of free provider quota. The operator's global OpenRouter free route remains an optional Discord-only fallback with AshenAI's shared caps; dashboard AI remains personal-BYOK-only.

## Live infrastructure checkpoint — 2026-12-17

- [x] Confirmed the dashboard Pages deployment and public unauthenticated transport smoke tests are recorded in the companion website repository's `DASHBOARD_STATUS.md`.
- [x] Confirmed Cloudflare Worker `ashenai-dashboard-api-proxy` has its `DASHBOARD_RELAY` Durable Object binding and `TUNNEL_UPDATE_SECRET` secret binding.
- [x] Confirmed Cloudflare Worker `ashenai` is deployed with `DB_D1` and `KV_NAMESPACE`; queried D1 and verified `users`, `user_keys`, and `oauth_tickets` tables exist.
- [ ] Configure the OpenRouter OAuth Worker secrets `OAUTH_SECRET`, `MASTER_KEY_B64`, and `GATEWAY_AUTH_SECRET`. Live secret inventory was empty at inspection; do not claim OpenRouter OAuth is production-ready until configured and tested.
- [ ] Redeploy/restart Wispbyte from the latest backend `main`. The last recorded live commit `fd8e7768d825fc9378abac03f70ddac1b01dabb3` is 11 commits behind the inspected backend `main` commit at that checkpoint.
- [ ] Re-run authenticated Discord dashboard acceptance tests after the latest Wispbyte deployment; existing public transport smoke tests do not cover signed-in mutations.

## Current release gates

These are operational checks, not claims that the integrations have already been verified live.

- [ ] Verify Cloudflare Worker secrets are present and correctly paired with the bot's `MASTER_KEY` and `GATEWAY_AUTH_SECRET`.
- [ ] Verify the remote D1 migration has been applied using the authenticated `/admin/d1-check` endpoint.
- [ ] Complete a test-account OpenRouter OAuth cycle: start, callback, key retrieval, chat use and remote deletion.
- [ ] Verify Discord application emoji upload and permissions with the live bot.
- [ ] Test `/imagine` and `/speak` against configured provider credentials and confirm Discord attachment delivery.
- [ ] Verify bot restart persistence for reminders, user keys, profiles and notes on the actual hosting volume.
- [ ] Verify website pages, mobile layout, legal links and production domain independently of bot CI.
- [ ] Confirm Docker image tag and production host restart procedure before a bot release.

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
- [x] Separate dashboard runtime: personal BYOK only; Bifrost requires `DASHBOARD_BIFROST_VIRTUAL_KEY`; no Discord virtual-key/global-key fallback.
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

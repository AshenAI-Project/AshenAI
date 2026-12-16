# AshenAI implementation plan

**Status snapshot:** 2026-12-16  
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


## Community Builder implementation — active (2026-12-16)

### Completed source slices
- [x] Strict version-1 declarative template schema and validator; no executable fields or embedded provider credentials.
- [x] Additive SQLite private-template storage and indexes.
- [x] Authenticated private template list/create/read/update/delete endpoints with CSRF on mutations.
- [x] Marketplace and Studio pages mirrored into the authoritative `ashenai-website` Pages repository.
- [x] OAuth `guilds` scope and encrypted short-lived Discord access-token storage.
- [x] Live guild discovery filtered by Manage Server/Administrator and AshenAI bot membership.
- [x] Per-request Discord permission revalidation for existing server settings.
- [x] Read/update existing allowed channel, Key Guard, auto-thread and server lore settings; no Discord resource creation/deletion.
- [x] Personal provider add/test/save/delete endpoints using AES-GCM vault storage.
- [x] Separate dashboard runtime. Direct mode uses only the supplied personal key; Bifrost mode requires `DASHBOARD_BIFROST_VIRTUAL_KEY` and does not reuse Discord's virtual key/global OpenRouter key.
- [x] Personal-key-only Playground endpoint and Studio UI.
- [x] Cloudflare Pages proxy allows PUT and DELETE for protected API mutations.
- [x] Provider isolation and schema/API authorization tests added.

### Not yet complete
- [ ] Community template submission/review/publishing, favorites, ratings and reports.
- [ ] Native Discord template URL import and documented Xenon/DiscordTemplates export adapters.
- [ ] Template version snapshots, changelog, remix and restore.
- [ ] AI structured suggestions with per-change approval/rejection.
- [ ] Full My Servers feature controls and channel-persona editing.
- [ ] Preview-first Discord structure reconciliation, explicit destructive confirmation, snapshots and rollback.
- [ ] Full live Discord OAuth, guild permission, provider and Playground browser verification.
- [ ] Production rollout after explicit owner approval.

### Verification
Latest observed GitHub Actions run at the server-settings API checkpoint: 406 Python tests executed; three failures remain in the existing provider-emoji sync tests (`test_cache_current_does_not_call_discord`, `test_unbundled_optional_provider_does_not_break_cache`, `test_version_change_recreates_application_emoji_with_new_image`). The newly added template, API-auth, migration and dashboard-runtime tests passed in that run. TypeScript Worker tests passed. Re-run CI after subsequent commits before release.

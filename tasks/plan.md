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

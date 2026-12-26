# AshenAI website and dashboard release checklist

Last reviewed: 26 December 2026 (latest code CI verified; live deployment and authenticated acceptance pending).

## Latest verified release checkpoint — 26 December 2026

- Latest `main`: `e584e554`.
- Latest `main` Python/TypeScript tests, Docker image build and CodeQL all passed.
- Latest independently confirmed Wispbyte deployment remains `3142051`; `main` has advanced since that deployment.
- The current Wispbyte connector reports the AI Pass inactive, so the live deployed SHA and current health cannot be rechecked until the pass is renewed.
- Homepage/dashboard shell and public health/readiness were previously observed healthy after deployment `3142051`; this does not establish authenticated OAuth or provider CRUD acceptance.
- PR #144's Starter BYOK recovery fix is historical and deployed at `d7a2f26`; subsequent releases are tracked in `docs/ASHENAI_END_TO_END_IMPLEMENTATION_ROADMAP.md` and `tasks/plan.md`.
- Keep all authenticated account, provider, and media tests owner-controlled.

## Production topology
- [ ] Production remains on one Wispbyte host.
- [ ] Bot, aiohttp API, OAuth callback, dashboard API and static site share `https://ashenai.freesrv.com`.
- [ ] No separate Pages Function, Worker relay, Bifrost service, API proxy or second database is required.
- [ ] Website source is bundled under `website/` and its local content fingerprint refreshes the staged site.
- [ ] Existing SQLite data remains on the persistent `/data` volume.
- [ ] Existing secrets and environment values are preserved.

## Public smoke checks
- [ ] Homepage loads.
- [ ] Commands reference matches implemented bot commands.
- [ ] Provider guide index and every linked guide load.
- [ ] Privacy and Terms describe BYOK and shared starter processing accurately.
- [ ] Dashboard shell loads and signed-out state is clear.
- [ ] Status page health agrees with `/healthz` and `/readyz`.
- [ ] `/api/v1` returns API metadata.
- [ ] No local page or asset links are broken.
- [ ] Mobile navigation, keyboard focus and reduced-motion behavior remain usable.

## Authenticated acceptance — owner-controlled session required
- [ ] Discord OAuth start, callback, state validation and session persistence work.
- [ ] Protected APIs return 401 without a session.
- [ ] Account identity renders after sign-in and remains after refresh.
- [ ] Personal provider add/test/remove works with a safe test credential.
- [ ] Server discovery and permission checks return only manageable bot-installed guilds.
- [ ] A supported server setting can be read, updated and reloaded.
- [ ] Template create/edit/submit/review/publish works.
- [ ] Template install preview/apply/history/rollback works in a test guild.
- [ ] Logout invalidates the session and protected APIs return 401.

## Bot and media acceptance
- [ ] `/setup` can configure and test a personal provider key.
- [ ] `/imagine` returns a valid image attachment using a configured image provider.
- [ ] `/speak` returns playable audio in the Great Sage voice.
- [ ] Voice is audible and intelligible in Discord playback.
- [ ] Media credentials remain encrypted and are not exposed in responses or logs.

## Honest limitations
- Historical usage charts and provider-performance history are not collected; do not display fabricated history.
- A public page load does not prove OAuth or authenticated workflows.
- A passing local-link checker does not test JavaScript runtime behavior, external providers, Discord interactions or OAuth.
- Do not claim a feature is live until its corresponding end-to-end acceptance has passed.

## Safe release sequence
1. Run `python3 website/scripts/check_site.py`.
2. Merge the website and backend changes together in AshenAI.
4. Verify the Wispbyte deploy commit.
5. If a free server is off, its owner starts it from the Wispbyte panel; do not attempt an automated restart.
6. Recheck public routes and health endpoints.
7. Perform authenticated tests only with explicit owner-controlled access and safe data.

Never expose secrets, restart the server without approval, or modify the persistent database during a website release.


## PR #144 historical post-deploy verification

- [x] Fix merged and deployed to Wispbyte.
- [x] Homepage and dashboard shell render.
- [x] Public health and readiness endpoints report bot/gateway ready after startup.
- [ ] Complete actual Discord Starter BYOK button interaction, including a deliberately invalid/test-safe credential and fallback behavior.
- [ ] Complete authenticated Discord OAuth, logout, session expiry and account-isolation tests with the operator's own Discord account.
- [ ] Successful chat, image and Great Sage voice provider calls remain unverified; no test should use a key with unknown billing status.

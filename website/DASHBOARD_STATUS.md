# AshenAI dashboard and website — current production status

Last reviewed: 18 December 2026.

## Active production architecture

AshenAI uses **one Wispbyte production host**:

1. The Discord bot and aiohttp application run together in the same process/container.
2. The aiohttp application serves the public website bundle, dashboard pages, API routes, Discord OAuth routes, and health endpoints from one origin.
3. The website source is bundled under `website/` in the AshenAI repository. The application fingerprints and stages the local assets at startup; no separate website directory is fetched.
4. SQLite remains on the configured persistent `/data` volume. Generated website files are staged beside the application, not on the read-only data mount.
5. The built-in AshenAI gateway routes provider requests in-process.

There is no active production dependency on Cloudflare Pages Functions, a Cloudflare Worker relay, Durable Objects, Bifrost, a second API host, or a second database. The legacy Cloudflare Pages project is retained for reference, but automatic production and preview deployments are disabled; existing Pages deployments are not the production site. Cloudflare Workers AI may still be used as an AI provider; that is distinct from hosting the website or backend. The legacy `ashenai` and `ashenai-oauth-gateway` Workers and their D1/KV resources remain in the account, but the current dashboard OpenRouter OAuth start path calls the same-host loopback API; those Worker resources are not part of the active request path. Their secret binding names are present, but secret values were not read and pairing with Wispbyte environment secrets was not asserted.

## Official URLs

- Website: https://ashenai.freesrv.com/
- Dashboard: https://ashenai.freesrv.com/dashboard/
- Status: https://ashenai.freesrv.com/status.html
- Discord OAuth callback: https://ashenai.freesrv.com/auth/discord/callback
- API info: https://ashenai.freesrv.com/api/v1
- Liveness: https://ashenai.freesrv.com/healthz
- Readiness: https://ashenai.freesrv.com/readyz

All public-origin environment settings and the Discord OAuth redirect must use the same official origin. Never document or expose secret values.

## Live public verification — 18 December 2026

The production origin was checked directly:

- Homepage loaded.
- Commands page loaded.
- Provider guides index loaded at `/guides/`.
- Privacy and Terms pages loaded.
- Dashboard shell loaded.
- Status page completed its browser-side health checks and displayed: **All monitored services operational**.
- Status details: Discord bot connected and ready; native AshenAI gateway ready; website operational; dashboard API and bot ready.
- `/healthz` returned `status: ok`, `bot_ready: true`, and `gateway_ready: true`.
- `/readyz` returned `status: ready`.
- `/api/v1` returned the API information document.

These are public, unauthenticated checks. They do not prove a signed-in Discord OAuth journey or every authenticated dashboard mutation.

A follow-up uncached check on 18 December 2026 also returned HTTP 200 for `/dashboard/insights.html`, `/dashboard/providers.html`, `/robots.txt`, and `/sitemap.xml`. `/healthz` and `/readyz` again reported the bot and in-process gateway ready. Authenticated workflows, live provider generation and restart persistence remain separate release gates.

## Dashboard behavior and boundaries

Implemented in source:
- Discord OAuth Authorization Code + PKCE and server-side sessions.
- Account identity and overview endpoints.
- Personal provider credential add/test/remove workflows.
- Manageable Discord server discovery and permission checks.
- Supported server settings.
- Template CRUD, submissions/review, versions, favorites, ratings/reviews, reports and notifications.
- Preview-first template installation and rollback for supported settings.
- CSRF validation and protected write endpoints.

Explicit limitations:
- Historical usage charts and provider-performance history are not collected. Insights must show an unavailable state rather than invented values.
- Legacy model/personality/character/privacy/owner pages may be read-only where no corresponding API exists.
- A page rendering successfully while signed out does not mean the user is authenticated.
- OAuth, key mutation, server-setting mutation, template publishing/installation/rollback and logout still require a real owner-controlled signed-in acceptance pass if not tested in the current release.

## Release procedure

1. Update the `website/` directory in AshenAI and run `python3 website/scripts/check_site.py`.
2. Merge the website and any matching backend changes together in AshenAI `main`.
3. Confirm Wispbyte's GitHub deployment reports the intended AshenAI commit.
4. If the Wispbyte free server is off, its owner must start it from the panel; deployment may be waiting until startup.
5. Verify the official website, guides, dashboard, status, health, readiness and API info routes.
6. Run authenticated acceptance only with the owner's Discord session and safe test data.

Do not restart the server as part of a source-only change. Do not move or delete the persistent database. Never put secrets in this document.

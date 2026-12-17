# Production deployment

## One production host: Wispbyte

AshenAI production is hosted on one Wispbyte server. The Discord bot, aiohttp API, Discord OAuth callback, dashboard API, and static website are served by the same application and origin.

- Public origin: `https://ashenai.freesrv.com`
- Dashboard: `https://ashenai.freesrv.com/dashboard/`
- Discord OAuth callback: `https://ashenai.freesrv.com/auth/discord/callback`
- Liveness: `https://ashenai.freesrv.com/healthz`
- Readiness: `https://ashenai.freesrv.com/readyz`

Do not create a separate production website, Pages Function, Worker relay, API proxy, or database. The public website is bundled under `website/` in AshenAI and staged locally at startup; no separate repository or remote website archive is needed.

## Required Wispbyte configuration

Keep the existing environment values and secrets intact. The public-origin settings must all use the same official origin:

- `PUBLIC_BASE_URL=https://ashenai.freesrv.com`
- `DASHBOARD_API_BASE_URL=https://ashenai.freesrv.com`
- `DASHBOARD_WEB_ORIGIN=https://ashenai.freesrv.com`
- `DASHBOARD_ORIGINS=https://ashenai.freesrv.com`
- `DISCORD_OAUTH_REDIRECT_URI=https://ashenai.freesrv.com/auth/discord/callback`

The Discord Developer Portal OAuth redirect must exactly match the callback above. The application must bind to `0.0.0.0` on Wispbyte's allocated primary port. Do not expose secret values in logs or documentation.

## Persistence and safety

- Keep the existing SQLite database on the configured persistent `/data` volume.
- Keep website staging under the application directory; do not put generated website files on a read-only data mount.
- Never delete, move, or recreate the database during a website deployment.
- Preserve existing secrets and provider credentials.
- Do not restart or stop the free server as part of a documentation or website-source change. The owner starts it from the Wispbyte panel when required.

## Website release workflow

1. Make website and backend changes in the same AshenAI branch/pull request where practical.
2. Run `python3 website/scripts/check_site.py` and fix every broken local reference.
3. Run the AshenAI Python test suite and required CI checks.
4. Merge the changes to `main`.
5. Let Wispbyte's configured GitHub deployment install the AshenAI commit. On a free server that is off, deployment waits until the owner starts it in the panel.
6. Verify the deployed commit and live routes. Do not claim a source change is live until Wispbyte has deployed it.

## Live acceptance checklist

- [ ] Homepage, commands, provider guides, privacy, terms and status load from the official origin.
- [ ] `/guides/` serves its index page (not a directory listing or 403).
- [ ] `/healthz` reports bot and gateway readiness.
- [ ] `/readyz` returns ready only when the bot and gateway are ready.
- [ ] Status page shows the same health state as those endpoints.
- [ ] Dashboard shell loads and clearly asks signed-out users to authenticate.
- [ ] Discord OAuth start and callback work end to end with an owner-controlled account.
- [ ] Protected APIs reject unauthenticated requests.
- [ ] Signed-in provider, server-settings and template workflows are tested safely.
- [ ] No production data or secrets were changed during the release.

Legacy static-host manifests in this repository are retained only as historical artifacts; they are not the AshenAI production deployment path. The legacy Cloudflare Pages project is retained for reference, but automatic production and preview deployments are disabled; existing Pages deployments are not the production site.

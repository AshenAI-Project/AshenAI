# AshenAI production deployment guide

**Target topology:** one Wispbyte server. The Discord bot, built-in AI gateway, public website, dashboard API, Discord OAuth, OpenRouter OAuth and SQLite database run together in the same Python process.

## 1. Runtime

- Select Python 3.12.
- Startup command: `python main.py`.
- Keep `/data` persistent.
- Set `DB_PATH=/data/ashen.db`.
- Set `SINGLE_HOST_MODE=1` to serve the website, dashboard API and OAuth callbacks on the same Wispbyte HTTPS origin.
- Set `PUBLIC_BASE_URL` to the exact assigned HTTPS subdomain, without a trailing slash.
- Do not hard-code `PORT`; Wispbyte supplies it.

AshenAI is built into the application. It calls provider APIs directly and handles credential resolution, bounded retries, circuit breaking, provider health, model fallback and safe error handling. It does not need a separate service or process.

## 2. Environment variables

Required:
- `DISCORD_TOKEN`
- `MASTER_KEY` — preserve the exact existing 32-byte base64 key.
- `SINGLE_HOST_MODE=1`
- `PUBLIC_BASE_URL=https://<assigned-wispbyte-subdomain>`
- `DASHBOARD_API_BASE_URL` and `DASHBOARD_WEB_ORIGIN` — set both to the same public origin.
- `GATEWAY_AUTH_SECRET` — long random secret for internal OpenRouter OAuth requests (only needed if using OpenRouter OAuth).
- `DB_PATH=/data/ashen.db`

For dashboard OAuth:
- `DISCORD_CLIENT_ID`
- `DISCORD_CLIENT_SECRET`

Optional Discord-only shared provider credentials (dashboard inference always uses the signed-in user's own credentials):
- `OPENROUTER_API_KEY`
- `CLOUDFLARE_ACCOUNT_ID`
- `CLOUDFLARE_API_TOKEN`
- `DEEPGRAM_API_KEY`
- `OWNER_ID`

No external gateway URL, virtual key or gateway admin credentials are required. `GATEWAY_AUTH_SECRET` protects the local OAuth start route only.

The operator-owned Discord OpenRouter route is permanently free-only. Its default daily caps are 100 requests and 50,000 estimated/reported tokens, with up to 10 concurrent requests. Set `OPENROUTER_GLOBAL_REQUEST_CAP`, `OPENROUTER_GLOBAL_TOKEN_CAP`, and `OPENROUTER_GLOBAL_CONCURRENT` before startup to change the defaults. The owner can change the request and token caps immediately with `/set_global_request_limit` and `/set_global_token_limit`; those values persist in SQLite across restarts. Personal Discord BYOK and dashboard inference do not consume these shared caps. Shared-route output is capped to 2,048 tokens or the remaining daily token budget, whichever is lower.

## 3. Data preservation

Before deployment, create a consistent SQLite backup of `/data/ashen.db`. Preserve the exact existing `MASTER_KEY`; changing it makes existing encrypted user credentials unreadable. Do not print secrets into logs or chat.

The database contains user settings, encrypted provider credentials, usage records, OAuth sessions and dashboard data. Keep it intact through deployment and restart tests.

## 4. OAuth and dashboard

The app configures same-host callback URLs from `PUBLIC_BASE_URL`.

Discord OAuth redirect:
```
https://<assigned-wispbyte-subdomain>/auth/discord/callback
```

OpenRouter OAuth callback:
```
https://<assigned-wispbyte-subdomain>/oauth/callback
```

The dashboard API and static website are served by the same AshenAI application in single-host mode. The legacy relay is disabled in this mode.

## 5. Acceptance checks

- [ ] Latest `main` deployment completes successfully.
- [ ] Bot logs into Discord and slash commands work.
- [ ] `/healthz` reports the in-process gateway ready.
- [ ] `/readyz` returns HTTP 200 after Discord connects.
- [ ] User BYOK credentials are tested and encrypted before saving.
- [ ] Provider failures activate bounded retries and cooldowns.
- [ ] One provider's outage does not crash the bot or API.
- [ ] Dashboard login, CSRF-protected key management and Playground work.
- [ ] Image generation returns valid image data.
- [ ] Great Sage TTS produces clear audio and Discord playback works.
- [ ] OAuth credentials and provider keys survive restart.
- [ ] No gateway sidecar, binary, URL, virtual key or external gateway host is used.

## 6. Cleanup

After the Wispbyte deployment and live smoke tests pass, remove the obsolete external gateway service and its unused secrets. Keep the old SQLite database and exact `MASTER_KEY`. Never delete user data as part of gateway cleanup.

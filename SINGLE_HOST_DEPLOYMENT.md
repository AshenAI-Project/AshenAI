# AshenAI — Wispbyte single-host deployment

AshenAI runs as one Python application on Wispbyte. The Discord bot, built-in AI gateway, website, dashboard API, Discord OAuth, OpenRouter OAuth and SQLite database share the same host. No second AI gateway service is required.

## Runtime

- Supported Python 3.12 runtime.
- Startup command: `python main.py`.
- `SINGLE_HOST_MODE=1` enables same-host website, dashboard API and OAuth routes and disables the legacy dashboard relay.
- `PUBLIC_BASE_URL` must be the assigned HTTPS Wispbyte subdomain, without a trailing slash.
- Wispbyte supplies `PORT`; do not hard-code it.
- `DB_PATH=/data/ashen.db` keeps SQLite on persistent storage.

AshenAI is an in-process Python module. It calls provider APIs directly and provides provider adapters, encrypted-key resolution, request timeouts, bounded retries, circuit breakers, provider health metrics, model fallback and usage accounting. It does not start a sidecar or download an external gateway binary.

## Hosting capacity

The 512 MB RAM / 1 GB disk Free server is suitable only for limited testing, not the complete production bot, website, dashboard and persistent database workload. Use a larger Wispbyte tier before production migration and verify memory, disk and restart behaviour under load. Image generation and TTS are outbound provider API calls; model inference is not run on the Wispbyte machine.

## Environment

Required or recommended variables:

- `DISCORD_TOKEN`
- `MASTER_KEY` — preserve the exact existing 32-byte base64 key; changing it makes existing encrypted credentials unreadable.
- `DISCORD_CLIENT_ID` and `DISCORD_CLIENT_SECRET` for dashboard login.
- `OWNER_ID`
- `GATEWAY_AUTH_SECRET` — long random secret for internal OpenRouter OAuth requests (required only if using OpenRouter OAuth).
- `SINGLE_HOST_MODE=1`
- `PUBLIC_BASE_URL=https://<assigned-wispbyte-subdomain>`
- `DASHBOARD_API_BASE_URL` and `DASHBOARD_WEB_ORIGIN` — set both to the same `PUBLIC_BASE_URL`.
- `DB_PATH=/data/ashen.db`
- Optional Discord-only shared provider defaults such as `OPENROUTER_API_KEY`, `CLOUDFLARE_ACCOUNT_ID`, `CLOUDFLARE_API_TOKEN` and `DEEPGRAM_API_KEY`. Dashboard inference must use the signed-in user's own saved provider credentials.

No external gateway URL, virtual key or gateway admin account is needed. The internal OAuth bearer secret is separate from the encryption key.

## Data and credential preservation

The persistent `/data` volume must retain `/data/ashen.db`. Keep the exact existing `MASTER_KEY` so saved user keys, OAuth credentials and dashboard session data remain decryptable. Back up SQLite consistently before any migration or destructive cleanup.

User API keys remain encrypted with AES-256-GCM and bound to the user/provider identity. Each user can save up to five keys per provider; chat, image and voice operations rotate to an eligible backup when an upstream fails before output is delivered. Personal credentials are never silently replaced with another user's key. Shared credentials are used only by the existing explicit global-fallback policies. Great Sage remains the one fixed masculine TTS voice.

## Database backup and restore

Use [the SQLite backup and restore runbook](docs/DATABASE_BACKUP_RESTORE.md) before schema changes or destructive maintenance. The online backup helper includes committed WAL data. Restore only after stopping AshenAI and passing `--confirm-offline`; it preserves a pre-restore copy automatically.

## Same-host URLs

Set the Discord Developer Portal OAuth2 redirect to:

```
https://<assigned-wispbyte-subdomain>/auth/discord/callback
```

OpenRouter OAuth callback:

```
https://<assigned-wispbyte-subdomain>/oauth/callback
```

The application derives same-host API and OAuth URLs from `PUBLIC_BASE_URL`. The bundled website is staged under `.ashenai/site` beside the application by default. `ASHENAI_SITE_DIR` can override that path if a writable location is required. Keep `/data` for persistent SQLite state; do not assume the Wispbyte data mount is writable for generated website files. Pages Functions are not part of the runtime.

## Acceptance checks

- [ ] Wispbyte deploy uses the latest `main` commit and starts with `python main.py`.
- [ ] `GET /healthz` returns HTTP 200 and includes built-in gateway health.
- [ ] `GET /readyz` returns HTTP 200 after Discord connects.
- [ ] Discord bot logs in and slash commands work.
- [ ] Chat requests work through direct provider adapters.
- [ ] Invalid credentials are reported safely and never leaked in logs.
- [ ] Rate limits, timeouts and provider 5xx failures activate bounded retries/circuit cooldowns.
- [ ] The dashboard can test and save personal provider keys without using a global key.
- [ ] Image generation returns a valid image payload.
- [ ] Great Sage TTS returns clear, correctly paced audio.
- [ ] Discord OAuth and OpenRouter OAuth callbacks work on the Wispbyte HTTPS origin.
- [ ] SQLite credentials and website files survive a restart.
- [ ] No external gateway process, URL, virtual key, runtime binary or gateway-specific configuration is required.

## Retirement

After the new code is deployed and the live Wispbyte smoke tests pass, retire the obsolete Render gateway service and remove its old credentials from hosting configuration. Do not delete the Wispbyte database or rotate `MASTER_KEY` during this cleanup.

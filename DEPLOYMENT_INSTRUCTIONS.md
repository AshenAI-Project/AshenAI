# AshenAI production deployment guide

**Target topology:** one Wispbyte premium server. The Discord bot, Bifrost, static website, dashboard API, Discord OAuth and OpenRouter OAuth all run inside that server. Cloudflare Pages, the dashboard relay Worker, the OpenRouter OAuth Worker and Render Bifrost are not part of the final runtime.

This file is the operational checklist. See [SINGLE_HOST_DEPLOYMENT.md](SINGLE_HOST_DEPLOYMENT.md) for the full hosting, environment, storage and rollback specification.

## 1. Single-host components

| Component | Production location | Runtime |
| --- | --- | --- |
| Discord bot | Wispbyte | Python 3.12, `python main.py` |
| Bifrost AI gateway | Same Wispbyte server | Official pinned standalone binary, loopback `127.0.0.1:8080` |
| Public website | Same Wispbyte server | Static files under persistent `/data/site` |
| Dashboard API and Discord OAuth | Same Wispbyte server | aiohttp on Wispbyte's assigned public `PORT` |
| OpenRouter OAuth/PKCE | Same Wispbyte server | Local aiohttp routes and the bot's encrypted SQLite store |
| Provider APIs | External provider endpoints only | OpenRouter, Deepgram, Cloudflare Workers AI, and user-selected providers |

Provider APIs remain external by design. They are not AshenAI hosting services. Cloudflare Workers AI credentials may still be used as an image-generation provider, but Cloudflare Pages/Workers are not needed to host the application.

## 2. Hosting requirement

The current Wispbyte Free server (512 MB RAM / 1 GB disk) is not sufficient for the full stack. Use Wispbyte Monthly Tier 5 (8 GB RAM / 2 vCores / 32 GB NVMe) for the combined bot and gateway. Bifrost's published minimum is 4 GB RAM and 2 vCPU; the additional memory is for Python, the dashboard/API, SQLite and operating overhead.

Wispbyte creates a new premium server; it does not convert the Free server in place. Keep the current Free server and its database untouched until migration is verified.

## 3. Wispbyte startup and environment

Select the supported **Python 3.12** image. Set the startup command to:

```sh
python main.py
```

Set:

- `SINGLE_HOST_MODE=1`
- `PUBLIC_BASE_URL=https://<your-wispbyte-subdomain>` (no trailing slash)
- Existing `DISCORD_TOKEN`
- Existing `MASTER_KEY` (preserve the exact 32-byte base64 key)
- Existing `GATEWAY_AUTH_SECRET`
- Existing `DISCORD_CLIENT_ID` and `DISCORD_CLIENT_SECRET`
- Existing `OWNER_ID`
- Existing provider credentials such as `OPENROUTER_API_KEY`, `DEEPGRAM_API_KEY`, and optional Cloudflare Workers AI credentials

Wispbyte supplies `PORT`; do not hard-code it. Keep `DB_PATH=/data/ashen.db`.

The runtime downloads Bifrost v2.9.1 from Maxim's official standalone binary endpoint and verifies its SHA-256 sidecar before running it. It downloads the pinned website bundle and stages it on the same persistent volume. Bifrost is mandatory in single-host mode: startup fails closed if the binary is unavailable or its health check fails.

Do not manually set Bifrost virtual keys, encryption key, setup token or admin credentials. The app generates and persists these under `/data`. The bot and dashboard receive separate virtual keys.

The old relay/Worker variables are no longer used after cutover: `DASHBOARD_RELAY_SECRET`, `TUNNEL_UPDATE_SECRET`, `OPENROUTER_OAUTH_GATEWAY_URL`, `OPENROUTER_OAUTH_REDIRECT_URI`, `DASHBOARD_API_BASE_URL`, `DASHBOARD_WEB_ORIGIN`, and `DISCORD_OAUTH_REDIRECT_URI`. The app configures its same-host URLs from `PUBLIC_BASE_URL`.

## 4. Persistent data

The Wispbyte `/data` volume must persist across restart and redeploy:

- `/data/ashen.db` — users, bot state and encrypted provider credentials
- `/data/site` — website files
- `/data/bifrost` — Bifrost config and state
- `/data/bifrost/bin/bifrost-http` — checksum-verified Bifrost binary
- `/data/.ashenai-bifrost-secrets.json` — generated gateway secrets (mode 0600)

Copy the database from the old server using a consistent SQLite backup. Preserve the exact `MASTER_KEY`; changing it makes existing encrypted user credentials unreadable.

The former OpenRouter OAuth Worker stored user keys encrypted under a separate Worker-only key in Cloudflare D1. Those records are not in the bot SQLite database. Migrate any existing OpenRouter OAuth keys through the authenticated old Worker retrieval endpoint and re-encrypt them under the bot `MASTER_KEY` before retiring the Worker. If there are no such records, users can reconnect using the new local OAuth callback.

## 5. Domain and authentication

Assign a Wispbyte HTTPS subdomain and set `PUBLIC_BASE_URL` to that exact origin.

Update the Discord Developer Portal OAuth2 redirect URL to:

```
https://<your-wispbyte-subdomain>/auth/discord/callback
```

OpenRouter OAuth callback:

```
https://<your-wispbyte-subdomain>/oauth/callback
```

The dashboard uses same-origin API calls. The public aiohttp listener serves both the website and API; Bifrost remains loopback-only and must never be exposed as a public port.

## 6. Cutover order

1. Create the Wispbyte premium Python 3.12 server and assign its HTTPS subdomain.
2. Configure the required environment variables without printing secret values.
3. Back up `/data/ashen.db` from the current Wispbyte server and transfer it to the new server, preserving `MASTER_KEY`.
4. Restore the database before first start.
5. Set `SINGLE_HOST_MODE=1` and `PUBLIC_BASE_URL`; start with `python main.py`.
6. Update the Discord OAuth redirect URL.
7. Complete every acceptance check below, including live Discord and dashboard tests.
8. Migrate any OpenRouter OAuth D1 credentials that exist.
9. Only after all tests pass, retire Render Bifrost and stop relying on Cloudflare Pages/Workers. Keep Cloudflare provider API access if Workers AI is still used for image generation.
10. Keep the old Wispbyte Free server until the final database and credential audit is complete; remove it only after a verified backup exists.

## 7. Production acceptance checklist

### Hosting and gateway
- [ ] `GET /healthz` returns HTTP 200 and reports `gateway_ready: true`.
- [ ] `GET /readyz` returns HTTP 200 after Discord is ready.
- [ ] Logs confirm the Bifrost checksum was verified and its loopback health check passed.
- [ ] Bifrost listens only on `127.0.0.1:8080`; it is not publicly exposed.
- [ ] Bifrost recovers after a process restart and remains healthy.
- [ ] The website and API remain available on the same Wispbyte HTTPS origin.

### Discord and dashboard
- [ ] Bot logs into Discord and slash commands work.
- [ ] `/setup` can complete OpenRouter OAuth using the local callback.
- [ ] OAuth credentials are encrypted in the local SQLite database and survive restart.
- [ ] Dashboard Discord login, session handling, CSRF-protected key management and Playground work.
- [ ] Both runtime and dashboard Bifrost virtual keys work independently.
- [ ] A user's own provider key is used for their requests; no shared key is substituted for a missing personal key.

### Media
- [ ] Image generation returns a valid image payload.
- [ ] Great Sage TTS returns clear, correctly paced audio and Discord playback is audible.
- [ ] Personal media credentials take priority over owner-configured shared defaults.
- [ ] Shared media defaults remain owner-only and subject to per-user daily usage caps.

### Persistence and capacity
- [ ] `/data/ashen.db`, website files, Bifrost binary, Bifrost databases and generated secrets persist after restart.
- [ ] No secrets are printed in logs or exposed by static file routes.
- [ ] RAM and CPU remain within plan limits under representative Discord + Bifrost + dashboard traffic.

## 8. Retirement and rollback

Do not delete or stop Render Bifrost, Cloudflare resources, or the old Wispbyte server before the new Wispbyte stack passes every acceptance check and any existing OpenRouter OAuth keys have been migrated.

If the new server fails acceptance, route users back to the previous working endpoint and keep the old Wispbyte database and Render Bifrost untouched. Never overwrite the old database with a newer unverified copy. Restore from the last known-good backup and correct the new server before retrying.

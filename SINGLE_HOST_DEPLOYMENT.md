# AshenAI — single-host Wispbyte deployment

This is the production target for the single-host migration. The Discord bot, Bifrost gateway, public website, dashboard API, Discord OAuth callback and OpenRouter OAuth callback run inside **one Wispbyte server**. Cloudflare Pages, the dashboard relay Worker, the OpenRouter OAuth Worker and Render Bifrost are not runtime dependencies in this topology.

## Required hosting capacity

The current Wispbyte Free server (512 MB RAM, 1 GB disk and a restricted shared CPU allocation) is not suitable for the combined production stack. Do not try to squeeze Bifrost into it.

Use Wispbyte Discord Bot Hosting **Monthly Tier 5** as the target: 8 GB RAM, 2 vCores and 32 GB NVMe storage (listed at €6.99/month when this guide was prepared). This is the smallest listed monthly tier with 2 vCores; Bifrost's published minimum is 4 GB / 2 vCPU. The extra RAM is for the Python bot, website/API, SQLite, OS/container overhead and Bifrost working memory.

Wispbyte creates a new premium server rather than converting the existing Free server in place. Keep the current Free server intact until data and live traffic have been migrated and verified.

## Wispbyte runtime

Use the supported **Python 3.12** Docker image in Wispbyte Startup. Do not select a custom Docker image or a different language runtime.

Set the startup command to:

```sh
python main.py
```

The app assembles the single-host stack on first start:

- The Python Discord bot and aiohttp API run in the same process.
- The website bundle is downloaded from the pinned public website repository commit and staged on the persistent `/data` volume. Cloudflare Pages Functions are excluded.
- Bifrost v2.9.1 is downloaded as the official standalone Linux binary from Maxim's release endpoint. The runtime verifies its SHA-256 sidecar before installing it under `/data/bifrost/bin`.
- Bifrost runs as a supervised child process on `127.0.0.1:8080`. It is never exposed as a public port.
- The aiohttp app serves the website, dashboard API, Discord OAuth and local OpenRouter OAuth on Wispbyte's assigned public `PORT`.

The GitHub Docker image workflow remains useful for standard Docker deployments, but Wispbyte's supported Python runtime is used directly. No nested Docker Engine, Docker Compose, or custom image support is required.

## Persistent storage

The `/data` volume must survive restarts and redeploys. It contains:

- `/data/ashen.db` — bot and user credentials database
- `/data/site` — downloaded static website
- `/data/bifrost` — Bifrost config, SQLite stores and runtime state
- `/data/bifrost/bin/bifrost-http` — verified standalone binary
- `/data/.ashenai-bifrost-secrets.json` — generated encryption, admin and virtual-key secrets (mode 0600)

Back up the whole `/data` volume and the exact existing `MASTER_KEY` together. Changing `MASTER_KEY` makes existing encrypted user credentials unreadable.

## Wispbyte environment

Set these in Startup → Environment variables on the new premium server. Copy the existing secret values from the current server without printing them.

| Variable | Required | Notes |
| --- | --- | --- |
| `SINGLE_HOST_MODE` | Yes | Set to `1`; makes Bifrost mandatory and disables the old Cloudflare relay |
| `PUBLIC_BASE_URL` | Yes | HTTPS Wispbyte subdomain assigned to the new server, with no trailing slash |
| `DISCORD_TOKEN` | Yes | Existing bot token |
| `MASTER_KEY` | Yes | Preserve the exact existing base64 32-byte key; required to decrypt existing SQLite credentials |
| `GATEWAY_AUTH_SECRET` | Yes | Preserve the existing high-entropy secret; authenticates bot-to-local OAuth gateway requests |
| `DISCORD_CLIENT_ID` | Dashboard login | Existing Discord application ID |
| `DISCORD_CLIENT_SECRET` | Dashboard login | Existing Discord application secret |
| `OWNER_ID` | Recommended | Discord owner ID |
| `OPENROUTER_API_KEY` | Optional | Operator-owned shared Discord route only; never a dashboard fallback |
| `DEEPGRAM_API_KEY` | Optional | Shared Great Sage voice fallback |
| `CLOUDFLARE_ACCOUNT_ID`, `CLOUDFLARE_API_TOKEN` | Optional | Workers AI provider credentials for image generation; these are provider credentials, not hosting dependencies |
| `BIFROST_VERSION` | Optional | Defaults to pinned `v2.9.1`; change only after a tested upgrade |
| `DB_PATH` | Set to | `/data/ashen.db` |
| `PORT` | Wispbyte-managed | Wispbyte injects the assigned public port; do not hard-code it |

Do not manually set `BIFROST_URL`, `BIFROST_VIRTUAL_KEY`, `DASHBOARD_BIFROST_VIRTUAL_KEY`, `BIFROST_ENCRYPTION_KEY`, `BIFROST_SETUP_TOKEN`, `BIFROST_ADMIN_USERNAME` or `BIFROST_ADMIN_PASSWORD`. The runtime generates and persists those secrets under `/data`, creates two distinct Bifrost virtual keys, and configures the bot to use the local gateway.

The following old relay/Worker variables are no longer used in single-host mode and should be removed after cutover: `DASHBOARD_RELAY_SECRET`, `TUNNEL_UPDATE_SECRET`, `OPENROUTER_OAUTH_GATEWAY_URL`, `OPENROUTER_OAUTH_REDIRECT_URI`, `DASHBOARD_API_BASE_URL`, `DASHBOARD_WEB_ORIGIN`, and `DISCORD_OAUTH_REDIRECT_URI`. The app sets its local URLs from `PUBLIC_BASE_URL`.

## Domain and Discord OAuth

Use a Wispbyte HTTPS subdomain attached to the new server. Set `PUBLIC_BASE_URL` to the exact HTTPS subdomain, for example `https://your-assigned-name.wisp.uno` (use the actual name assigned in the panel).

In the Discord Developer Portal, update the OAuth2 redirect URL to:

```
https://<your-wispbyte-subdomain>/auth/discord/callback
```

OpenRouter OAuth uses:

```
https://<your-wispbyte-subdomain>/oauth/callback
```

The app generates this callback from `PUBLIC_BASE_URL`. The dashboard frontend uses same-origin API calls; Pages Functions and the Cloudflare relay Worker are not used.

## Data migration

1. Keep the existing Wispbyte Free server running and unchanged while preparing the new premium server.
2. Make a consistent SQLite backup of `/data/ashen.db` from the old server. Preserve the exact existing `MASTER_KEY`; changing it makes existing encrypted user credentials unreadable.
3. Transfer the database backup and any required user assets to the new server's `/data` volume. Restore it as `/data/ashen.db` before first production start.
4. Copy the existing bot secrets to the new server, then add `SINGLE_HOST_MODE=1` and the new `PUBLIC_BASE_URL`.
5. Assign the Wispbyte subdomain and update the Discord Developer Portal redirect URL.
6. Start the new server using Python 3.12 and `python main.py`. Do not remove the old server or its database yet.

The OpenRouter OAuth Worker previously stored OAuth credentials encrypted under a separate Worker-only key in Cloudflare D1. Those credentials are not automatically portable by copying the bot SQLite database. Migrate them with the authenticated Worker key-retrieval endpoint and re-encrypt them under the bot's `MASTER_KEY` before retiring that Worker. If no existing OpenRouter OAuth credentials are present, this step can be skipped; users can reconnect through the local OAuth callback.

## Required acceptance checks before retirement

- `GET /healthz` returns HTTP 200 and reports `gateway_ready: true`.
- `GET /readyz` returns HTTP 200 after Discord is ready.
- Bot startup log confirms the official Bifrost binary passed checksum verification and the local health check succeeded; single-host startup must fail closed if Bifrost is missing or unhealthy.
- Discord bot logs in and slash commands work.
- A user can complete `/setup` with OpenRouter OAuth; the callback saves the credential encrypted to the local SQLite database.
- Dashboard Discord login, session, CSRF-protected key management and Playground work on the Wispbyte subdomain.
- Bifrost inference works for both OpenAI-compatible and Anthropic BYOK routes using the two separate virtual keys.
- Image generation and Great Sage TTS produce valid payloads and audible playback.
- Restart the server and verify the SQLite database, user credentials, downloaded site, Bifrost binary and Bifrost state persist.
- Check RAM/CPU under representative bot + gateway traffic and ensure the 8 GB / 2 vCore plan is not continuously saturated.

Only after every check passes:
- Retire the old Render Bifrost service.
- Stop using the Cloudflare Pages site and the two dashboard/OAuth Workers; keep provider API access such as Cloudflare Workers AI if it is still selected for image generation.
- Keep the old Wispbyte Free server until the final database and OAuth credential audit confirms nothing was missed; then remove it.

## Rollback

If the new server fails acceptance, stop routing users to the new Wispbyte subdomain and keep the old Wispbyte Free server and Render Bifrost untouched. Do not overwrite the old SQLite database with a newer copy. Fix the Python runtime/configuration on the premium server and retry from the last verified backup.

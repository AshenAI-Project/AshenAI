# AshenAI — single-host Wispbyte deployment

This is the production target for the single-host migration. The bot, Bifrost gateway, public website, dashboard API, Discord OAuth callback and OpenRouter OAuth callback run in one Wispbyte server/container. Cloudflare Pages, the dashboard relay Worker, the OpenRouter OAuth Worker, and Render Bifrost are not runtime dependencies in this topology.

## Required hosting capacity

The current Wispbyte Free server (512 MB RAM, 1 GB disk and a restricted shared CPU allocation) is not suitable for the combined production stack. Do not try to squeeze Bifrost into it.

Use Wispbyte Discord Bot Hosting **Monthly Tier 5** as the target: 8 GB RAM, 2 vCores and 32 GB NVMe storage (listed at €6.99/month when this guide was prepared). This is the smallest listed Wispbyte monthly tier with 2 vCores; Bifrost itself has a 4 GB / 2 vCPU minimum. The extra RAM is for the Python bot, website/API, SQLite, OS/container overhead and Bifrost working memory.

Wispbyte creates a new premium server rather than converting the existing Free server in place. Keep the current Free server intact until data and live traffic have been migrated and verified.

## Image and runtime

The root `Dockerfile` builds a single image containing:

- AshenAI Python Discord bot and aiohttp API
- Bifrost HTTP v2.9.1, running as a supervised local child process on loopback port 8080
- The current static website from `resheeruu/ashenai-website`
- Dashboard and OAuth routes served by the same aiohttp listener on Wispbyte's assigned public port

GitHub Actions builds and publishes `xykel/ashenai:latest` and an immutable commit tag. The Wispbyte server must use the published custom image `xykel/ashenai:latest`, not the stock Python image, for Bifrost to be present. The container command is `python main.py`.

The only public listener is the aiohttp app on Wispbyte's assigned `PORT`. Bifrost binds to `127.0.0.1:8080` and is never exposed as a public port. The persistent `/data` volume contains `ashen.db`, Bifrost state and generated Bifrost secrets.

## Wispbyte environment

Set these in Startup → Environment variables on the new premium server. Copy the existing secret values from the current server without printing them.

| Variable | Required | Notes |
| --- | --- | --- |
| `SINGLE_HOST_MODE` | Yes | Set to `1`; makes Bifrost mandatory and disables the old Cloudflare relay |
| `PUBLIC_BASE_URL` | Yes | HTTPS Wispbyte subdomain assigned to the new server, with no trailing slash |
| `DISCORD_TOKEN` | Yes | Existing bot token |
| `MASTER_KEY` | Yes | Preserve the exact existing base64 32-byte key; required to decrypt the existing SQLite credentials |
| `GATEWAY_AUTH_SECRET` | Yes | Preserve the existing high-entropy secret; authenticates bot-to-local OAuth gateway requests |
| `DISCORD_CLIENT_ID` | Dashboard login | Existing Discord application ID |
| `DISCORD_CLIENT_SECRET` | Dashboard login | Existing Discord application secret |
| `OWNER_ID` | Recommended | Discord owner ID |
| `OPENROUTER_API_KEY` | Optional | Operator-owned shared Discord route only; never a dashboard fallback |
| `DEEPGRAM_API_KEY` | Optional | Shared Great Sage voice fallback |
| `CLOUDFLARE_ACCOUNT_ID`, `CLOUDFLARE_API_TOKEN` | Optional | Workers AI provider credentials for image generation; these are provider API credentials, not hosting dependencies |
| `DB_PATH` | Set by image | `/data/ashen.db` |
| `PORT` | Wispbyte-managed | Do not hard-code; Wispbyte injects the assigned public port |

Do not manually set `BIFROST_URL`, `BIFROST_VIRTUAL_KEY`, `DASHBOARD_BIFROST_VIRTUAL_KEY`, `BIFROST_ENCRYPTION_KEY`, `BIFROST_SETUP_TOKEN`, `BIFROST_ADMIN_USERNAME` or `BIFROST_ADMIN_PASSWORD`. The single-host runtime generates and persists those secrets under `/data`, creates two distinct Bifrost virtual keys, and configures the bot to use the local gateway.

The following old relay/Worker variables are no longer used in single-host mode and should be removed after cutover: `DASHBOARD_RELAY_SECRET`, `TUNNEL_UPDATE_SECRET`, `OPENROUTER_OAUTH_GATEWAY_URL`, `OPENROUTER_OAUTH_REDIRECT_URI`, `DASHBOARD_API_BASE_URL`, `DASHBOARD_WEB_ORIGIN`, and `DISCORD_OAUTH_REDIRECT_URI`. The app sets its local URLs from `PUBLIC_BASE_URL`.

## Domain and Discord OAuth

Use a Wispbyte HTTPS subdomain attached to the new server. Wispbyte does not currently attach a custom domain directly. Set `PUBLIC_BASE_URL` to the exact HTTPS subdomain, for example `https://your-assigned-name.wisp.uno` (use the actual name assigned in the panel).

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
6. Start the new server using `xykel/ashenai:latest`. Do not remove the old server or its database yet.

The OpenRouter OAuth Worker previously stored OAuth credentials encrypted under a separate Worker-only key in Cloudflare D1. Those credentials are not automatically portable by copying the bot SQLite database. Migrate them with the authenticated Worker key-retrieval endpoint and re-encrypt them under the bot's `MASTER_KEY` before retiring that Worker. If no existing OpenRouter OAuth credentials are present, this step can be skipped; users can reconnect through the local OAuth callback.

## Required acceptance checks before retirement

- `GET /healthz` returns HTTP 200.
- `GET /readyz` returns HTTP 200 after Discord is ready.
- `GET /health` on the internal Bifrost loopback endpoint returns healthy from inside the container.
- Bot startup log confirms the local Bifrost health check succeeded; single-host startup must fail closed if Bifrost is missing or unhealthy.
- Discord bot logs in and slash commands work.
- A user can complete `/setup` with OpenRouter OAuth; the callback saves the credential encrypted to the local SQLite database.
- Dashboard Discord login, session, CSRF-protected key management and Playground work on the Wispbyte subdomain.
- Bifrost inference works for both OpenAI-compatible and Anthropic BYOK routes using the two separate virtual keys.
- Image generation and Great Sage TTS produce valid payloads and audible playback.
- Restart the server and verify the SQLite database, user credentials and Bifrost state persist.
- Check RAM/CPU under representative bot + gateway traffic and ensure the 8 GB / 2 vCore plan is not continuously saturated.

Only after every check passes:
- Retire the old Render Bifrost service.
- Stop using the Cloudflare Pages site and the two dashboard/OAuth Workers; keep provider API access such as Cloudflare Workers AI if it is still selected for image generation.
- Keep the old Wispbyte Free server until the final database and OAuth credential audit confirms nothing was missed; then remove it.

## Rollback

If the new server fails acceptance, stop routing users to the new Wispbyte subdomain and keep the old Wispbyte Free server and Render Bifrost untouched. Do not overwrite the old SQLite database with a newer copy. Fix the image/configuration on the premium server and retry from the last verified backup.

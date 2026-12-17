# AshenAI dashboard authentication and relay architecture

**Last verified:** 17 December 2026

The dashboard has two separate Cloudflare Workers and two separate OAuth/security responsibilities. Do not confuse them.

## 1. Browser-to-bot dashboard path

The production dashboard is hosted at:

- https://ashenai-website.pages.dev/dashboard/

The website's Cloudflare Pages Functions forward same-origin `/auth/*` and `/api/*` requests to the dashboard proxy Worker:

- `ashenai-dashboard-api-proxy.master-russel159.workers.dev`

The proxy Worker uses a Durable Object binding named `DASHBOARD_RELAY` (class `DashboardRelay`). The bot initiates an outbound authenticated WebSocket to `/_internal/agent`. The Worker forwards browser API requests over that socket, and the bot relays them to its local aiohttp API on loopback. The API is not exposed as a public Wispbyte port.

This is the active relay design. It does **not** use a Cloudflare Quick Tunnel or a temporary `trycloudflare.com` hostname.

### Required shared relay secret

The proxy Worker has a secret binding named `TUNNEL_UPDATE_SECRET`. The bot reads `DASHBOARD_RELAY_SECRET` first, then `TUNNEL_UPDATE_SECRET`. Configure the same high-entropy random value on both sides:

- Cloudflare Worker `ashenai-dashboard-api-proxy`: secret `TUNNEL_UPDATE_SECRET`
- Wispbyte bot environment: `DASHBOARD_RELAY_SECRET` (preferred) or `TUNNEL_UPDATE_SECRET`

Do not commit this value or paste it into chat. The proxy Worker must reject unauthenticated relay sockets and origin updates.

### Bot environment for Discord dashboard login

Set these on Wispbyte:

- `DISCORD_CLIENT_ID`
- `DISCORD_CLIENT_SECRET`
- `MASTER_KEY` — base64-encoded 32-byte AES-GCM key used by the bot's encrypted credential vault.
- `DASHBOARD_RELAY_SECRET` — shared with the proxy Worker.
- `OWNER_ID` — Discord user ID authorized for owner-only template moderation.

The bot sets the stable Pages API base URL and Discord callback/origin values when its relay starts. Register this exact Discord OAuth callback in the Discord Developer Portal:

`https://ashenai-website.pages.dev/auth/discord/callback`

Required Discord OAuth scopes: `identify` and `guilds`.

## 2. Dashboard Discord OAuth and sessions

Discord login is handled by the bot's aiohttp API, through the same-origin Pages proxy. The bot uses Authorization Code flow, opaque server-side sessions, encrypted OAuth access/refresh tokens, host-only secure cookies and CSRF-protected mutations.

Server-management operations re-check the user's current Discord Manage Server/Administrator permission and confirm AshenAI is installed in the guild. Browser code never receives Discord OAuth access or refresh tokens.

The backend exposes:

- `GET /auth/discord` and `GET /auth/discord/callback`
- `GET /api/v1/me`
- `GET /api/v1/servers`
- `GET /api/v1/servers/{guild_id}/settings`
- `PUT /api/v1/servers/{guild_id}/settings`
- `POST /api/v1/logout`
- Personal provider-key, Playground, template marketplace, import, review, notification, version, and installation endpoints under `/api/v1/*`.

Dashboard AI uses only the signed-in user's saved provider credential. It does not fall back to the Discord global OpenRouter key.

## 3. Separate OpenRouter OAuth Worker

The Worker named `ashenai` is a separate service for the bot's OpenRouter OAuth/PKCE credential flow. It is **not** the dashboard proxy Worker and does not handle Discord dashboard login.

Its deployed bindings are:

- D1: `DB_D1` → `ashenai-oauth-credentials`
- KV: `KV_NAMESPACE` → `ashenai-oauth-sessions`

The D1 schema has been checked in the live account. It contains `users`, `user_keys`, and `oauth_tickets` (plus Cloudflare's internal `_cf_KV` table).

### Required Worker secrets

The current Worker secret inventory has not been re-checked in this source-only pass. Verify that all three secrets exist before relying on OpenRouter OAuth:

- `OAUTH_SECRET` — base64-encoded random 32-byte secret used for OAuth ticket signing.
- `MASTER_KEY_B64` — a dedicated random 32-byte base64 key used only by this Worker. Keep it separate from the bot's local `MASTER_KEY`.
- `GATEWAY_AUTH_SECRET` — high-entropy bot-to-Worker bearer secret; must exactly match the bot's `GATEWAY_AUTH_SECRET`.

Never put secret values in `wrangler.toml`, GitHub source, issues, logs, or chat. Use the Cloudflare Worker Secrets interface or the documented Wrangler secret commands.

The Worker is deployed as `ashenai.master-russel159.workers.dev`. Its deployment is manual-only via the protected production GitHub Environment. Do not deploy it on every push to `main`.

## 4. Release verification

Before calling the dashboard production-ready:

1. Configure and verify the proxy Worker's `TUNNEL_UPDATE_SECRET` and the matching Wispbyte relay secret.
2. Confirm the bot runtime starts the authenticated WebSocket relay and reports a connected state.
3. Confirm `https://ashenai-website.pages.dev/auth/discord` reaches the bot API through Pages Functions and the relay.
4. Complete Discord login using an owner-controlled test account.
5. Confirm `/api/v1/me`, manageable server discovery, server settings read/write, personal provider save/test/delete, template preview/apply/rollback, and logout.
6. Verify unauthorized origins, missing CSRF tokens, non-manageable guilds and non-member guilds are rejected.
7. Configure the three OpenRouter Worker secrets separately, then test OAuth start, callback, key retrieval and remote key deletion.

A successful Pages deployment or Worker deployment is not a substitute for these end-to-end checks.

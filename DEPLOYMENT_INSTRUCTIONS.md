# AshenAI deployment and production release guide

**Last verified:** 17 December 2026

This document describes the actual production topology. CI publishing an image does not restart Wispbyte. A Pages deployment does not verify the bot API relay. Keep those release steps separate.

## Current source release checkpoint — 17 December 2026

- Functional media release source is in `main` at `dc3359728c07b297fef2c1c34d63c6bfa44f9846`; the latest release/documentation snapshot is `5be32db705506959a96cc4ec65968f3edb14508a`.
- Python unit tests passed: **459 tests**. TypeScript Worker typecheck and tests passed: **24 tests**. [GitHub Actions](https://github.com/resheeruu/AshenAI/actions/runs/49948389348).
- Docker image build/push passed: [GitHub Actions](https://github.com/resheeruu/AshenAI/actions/runs/49948389262). Immutable image: `xykel/ashenai:5be32db705506959a96cc4ec65968f3edb14508a` (also tagged `latest` at that build); manifest digest `sha256:da816d070375e8a424ed6f6024266eed10feb08a706d2995c75547990781106d`.
- This release includes the fixed Great Sage voice, owner-only encrypted shared image/voice defaults in `/setup`, personal-key priority, and per-user daily caps for shared usage.
- **Not implied by CI:** Wispbyte deployment/restart, live image or TTS provider requests, audible playback, dashboard sign-in, or OpenRouter OAuth acceptance. Verify these independently using the checklist below.

## 1. Production components

| Component | Purpose | Deployment |
| --- | --- | --- |
| AshenAI bot + aiohttp API | Discord runtime, authenticated dashboard API, local SQLite | Wispbyte, repository `resheeruu/AshenAI`, branch `main` |
| Dashboard website | Dashboard frontend and same-origin Pages Functions | Cloudflare Pages from `resheeruu/ashenai-website` |
| Dashboard proxy Worker | Browser-to-bot WebSocket relay using Durable Objects | Cloudflare Worker `ashenai-dashboard-api-proxy` |
| OpenRouter OAuth Worker | OpenRouter OAuth/PKCE code exchange and encrypted D1 credentials | Cloudflare Worker `ashenai` |
| Bifrost (optional; currently disabled in production) | Shared inference gateway with per-request BYOK and virtual-key governance | Direct-provider mode on Wispbyte; legacy Render instance retained temporarily for rollback |

## 2. Wispbyte bot runtime

The startup entry point is `main.py`. The bot starts the aiohttp API through `bot.api.start_api` and starts `bot.dashboard_relay.DashboardRelay`. The API binds to loopback when the authenticated dashboard relay is enabled; the proxy Worker reaches it only through the bot's outbound WebSocket connection.

Set the following secrets/environment values in Wispbyte:

| Variable | Required | Purpose |
| --- | --- | --- |
| `DISCORD_TOKEN` | Yes | Discord bot token |
| `MASTER_KEY` | Yes | Base64-encoded 32-byte AES-GCM key for encrypted local credentials |
| `DISCORD_CLIENT_ID` | Dashboard login | Discord OAuth application ID |
| `DISCORD_CLIENT_SECRET` | Dashboard login | Discord OAuth application secret |
| `DASHBOARD_RELAY_SECRET` | Dashboard relay | Must match proxy Worker `TUNNEL_UPDATE_SECRET` |
| `OWNER_ID` | Owner moderation | Discord user ID allowed to review community template submissions |
| `GATEWAY_AUTH_SECRET` | OpenRouter OAuth | Must match the OpenRouter OAuth Worker secret |
| `OPENROUTER_API_KEY` | Optional | Operator-owned shared `openrouter/free` Discord route; never used as dashboard fallback |
| `CLOUDFLARE_ACCOUNT_ID`, `CLOUDFLARE_API_TOKEN`, `DEEPGRAM_API_KEY` | Optional fallback | Shared image/Great Sage credentials if no owner-configured encrypted `/setup` default exists |
| `BIFROST_URL`, `BIFROST_VIRTUAL_KEY`, `DASHBOARD_BIFROST_VIRTUAL_KEY` | Optional | Only after a separate Bifrost deployment and virtual-key setup |

Use persistent storage for the bot SQLite database at `DB_PATH` (default `data/ashen.db`). Confirm the actual Wispbyte volume mapping before replacing or clearing containers. Do not expose the aiohttp API on a public port when the relay is enabled.

### Wispbyte release steps

1. Confirm the intended repository and `main` commit.
2. Confirm all required environment variables exist without printing their values.
3. Deploy the current Docker image or repository build using Wispbyte's supported deployment controls.
4. Restart the bot only after confirming the persistent data volume is mounted.
5. Check logs for Discord connection, API readiness and authenticated dashboard relay connection.
6. Verify `/healthz` and `/readyz` locally or through the authorized relay diagnostics.
7. Run the live acceptance tests in section 7.

A GitHub Docker image build/push does not perform steps 3–6.

## 3. Cloudflare Pages website

The website repository is `resheeruu/ashenai-website`. It deploys to:

`https://ashenai-website.pages.dev`

Pages Functions `functions/api/[[path]].js` and `functions/auth/[[path]].js` forward same-origin API/auth requests to the dashboard proxy Worker. Verify both website checks and the Pages deployment workflow after each UI change.

## 4. Dashboard proxy Worker

Worker name: `ashenai-dashboard-api-proxy`

Stable Worker URL:

`https://ashenai-dashboard-api-proxy.master-russel159.workers.dev`

It has a Durable Object binding `DASHBOARD_RELAY` (class `DashboardRelay`) and a secret binding `TUNNEL_UPDATE_SECRET`. The bot opens an outbound authenticated WebSocket at `/_internal/agent`; the Worker sends browser requests through this connection to the bot's loopback API.

Set the same random value as:

- Cloudflare Worker secret: `TUNNEL_UPDATE_SECRET`
- Wispbyte environment: `DASHBOARD_RELAY_SECRET` (preferred) or `TUNNEL_UPDATE_SECRET`

The bot-side code uses the stable Pages origin and does not need a public Wispbyte API hostname, Quick Tunnel, or temporary trycloudflare domain. Keep the relay secret private and rotate both sides together.

## 5. OpenRouter OAuth Worker and D1

Worker name: `ashenai`

URL:

`https://ashenai.master-russel159.workers.dev`

Bindings verified in Cloudflare:

- `DB_D1` → D1 database `ashenai-oauth-credentials`
- `KV_NAMESPACE` → KV namespace `ashenai-oauth-sessions`

The D1 database schema was queried live and contains `users`, `user_keys`, and `oauth_tickets`. The checked-in migration is `migrations/20261207_oauth_credentials.sql`.

### Required Worker secrets

The current Worker secret inventory has not been re-checked in this source-only pass. Before relying on OpenRouter OAuth, inspect the secret names in Cloudflare (never reveal values) and configure any missing items:

- `OAUTH_SECRET`: base64-encoded random 32-byte secret.
- `MASTER_KEY_B64`: a separate, random 32-byte base64 key used only by this Worker to encrypt its D1 records. Do **not** reuse the bot's `MASTER_KEY`.
- `GATEWAY_AUTH_SECRET`: long random bearer secret matching the bot's `GATEWAY_AUTH_SECRET`.

Use Cloudflare Worker Secrets or Wrangler secret commands. Never commit or echo the values. The Worker deployment workflow is manual-only and uses the protected `production` GitHub Environment. Its preflight now checks that all three Worker secrets (`OAUTH_SECRET`, `MASTER_KEY_B64`, `GATEWAY_AUTH_SECRET`) exist and that the D1 tables are present before deploying. It intentionally refuses to deploy while any required secret is missing. Do not deploy it on every push.

After setting secrets, verify OAuth start, callback, encrypted key retrieval, bot-side use and remote credential deletion with a test account. A deployed Worker with missing secrets is not a working OAuth service.

## 6. Optional Bifrost gateway

**Production migration status — 17 December 2026:** Wispbyte is configured with an empty `BIFROST_URL` and no `BIFROST_VIRTUAL_KEY`, selecting AshenAI's supported direct-provider mode on its next restart/deploy. This avoids coupling the bot to the legacy Render gateway and avoids running a second memory-intensive service inside the 512 MB Wispbyte Free container. The Render Bifrost service is retained temporarily as a rollback target until direct-provider and dashboard acceptance tests pass. Do not delete it before those checks.

Bifrost is an optional, separate inference gateway. It does not provide free provider quota. AshenAI uses it to apply gateway-level virtual-key governance while passing each user's provider API key directly per request.

The repository contains a pinned deployment bundle:

- `bifrost/docker-compose.yml`
- `bifrost/config.json`
- `bifrost/.env.example`
- `bifrost/README.md`

The Compose service pins `maximhq/bifrost:v2.9.1`, persists `/app/data`, and binds to loopback by default. If the bot is on another host, bind only to a private interface IP and firewall the port to the bot host; do not expose the admin/API port publicly.

Create two different Bifrost virtual keys:

- `ashenai-runtime` → set as bot secret `BIFROST_VIRTUAL_KEY`.
- `ashenai-dashboard` → set as bot secret `DASHBOARD_BIFROST_VIRTUAL_KEY`.

Set `BIFROST_URL` only after the private HTTPS endpoint and both keys are tested. Dashboard requests fail closed if the dashboard virtual key is missing. Direct-provider mode remains available when `BIFROST_URL` is empty. See `docs/bifrost.md` and `bifrost/README.md`.

Do not host Bifrost inside the Wispbyte Free bot container without a separate resource assessment. Keep its persistent data and encryption key backed up.

### Shared media defaults
- [ ] Bot owner can open `/setup` and see **Set Shared Default** in Imagine and Great Sage Voice.
- [ ] Non-owner users do not see the shared-default action and cannot submit a global-default modal.
- [ ] Owner can test and save Cloudflare/Zhipu image or Deepgram voice credentials; failed tests leave the prior default unchanged.
- [ ] Personal media credentials override shared defaults; users without personal keys inherit the owner default.
- [ ] Shared defaults and environment fallbacks are subject to the per-user daily shared-use cap.

## 7. Production acceptance checklist

### Bot and relay
- [ ] Wispbyte is running the intended current `main` image/commit.
- [ ] SQLite database is on persistent storage and survives a controlled restart.
- [ ] Discord bot connects and application commands sync.
- [ ] Authenticated relay connects to the proxy Worker.
- [ ] Pages `/auth/*` and `/api/*` successfully reach the bot API.

### Discord dashboard
- [ ] Discord OAuth login/callback works with `identify guilds` scopes.
- [ ] Session cookie is Secure, HttpOnly, host-only and SameSite policy is correct.
- [ ] CSRF-protected mutations reject missing/invalid tokens.
- [ ] Only Manage Server/Administrator guilds with AshenAI installed are visible/manageable.
- [ ] Provider keys save/test/delete and are never returned to browser.
- [ ] Dashboard Playground uses only the signed-in user's personal key.
- [ ] Template preview is read-only; apply creates supported resources; rollback deletes only resources created by that installation.
- [ ] Community submission review, report moderation, version restore, favorites, reviews and creator notifications work.
- [ ] Server settings and channel personas persist and render correctly on mobile.

### OpenRouter OAuth
- [ ] All three Worker secrets are configured.
- [ ] OAuth PKCE start/callback/key retrieval works.
- [ ] The bot can use the user's own OpenRouter credential.
- [ ] Remote deletion is confirmed by the Worker.

### Bifrost (only if enabled)
- [ ] Private Bifrost endpoint health passes.
- [ ] Both virtual keys exist and have correct provider/model allowlists.
- [ ] Direct provider key passthrough works for OpenAI-compatible and Anthropic routes.
- [ ] Invalid/missing virtual keys fail closed.
- [ ] Content logging is disabled, and no shared provider-key pool/fallback can substitute another user's credential.
- [ ] Two test users' provider keys remain isolated.

## 8. CI and deployment distinction

- Backend Tests workflow validates Python and Worker TypeScript code.
- Docker workflow builds and pushes the bot image; it does not restart Wispbyte.
- Website checks validate the website; Pages deployment publishes the website.
- OpenRouter OAuth Worker deployment is manual-only and must be approved separately.
- Bifrost deployment is a separate Docker Compose operation.

A green workflow is necessary but does not prove live Discord, Worker secrets, relay connectivity, Bifrost health, provider credentials, or persistent host storage.

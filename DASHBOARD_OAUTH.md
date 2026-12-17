# AshenAI dashboard and OAuth — single-host architecture

**Target runtime:** one Wispbyte Python application. The Discord bot, website, dashboard API, Discord OAuth, OpenRouter OAuth, provider-key manager and SQLite database run on the same host.

There is no required Cloudflare relay Worker, external OAuth Worker, Bifrost service, or separate gateway host.

## 1. Public origin

Set the following environment variables to the same assigned Wispbyte HTTPS origin:

- `PUBLIC_BASE_URL`
- `DASHBOARD_API_BASE_URL`
- `DASHBOARD_WEB_ORIGIN`

Example shape: `https://<assigned-wispbyte-subdomain>`

Set `SINGLE_HOST_MODE=1`. AshenAI serves its static website, dashboard and API from that origin. The legacy relay is disabled. Browser CORS is limited to the configured public origin and any exact origins explicitly listed in `DASHBOARD_ORIGINS`.

## 2. Discord dashboard login

Required environment variables:

- `DISCORD_CLIENT_ID`
- `DISCORD_CLIENT_SECRET`
- `MASTER_KEY` — the existing base64-encoded 32-byte AES-256-GCM key.
- `PUBLIC_BASE_URL`
- `DASHBOARD_API_BASE_URL`
- `DASHBOARD_WEB_ORIGIN`

Register this callback in the Discord Developer Portal:

```
https://<assigned-wispbyte-subdomain>/auth/discord/callback
```

Required OAuth scopes are `identify` and `guilds`. Dashboard sessions are opaque random tokens stored as hashes in SQLite. OAuth access/refresh tokens are encrypted at rest. Mutating requests require the session's CSRF token. Browser code never receives Discord OAuth tokens or provider API keys.

## 3. OpenRouter OAuth

OpenRouter OAuth/PKCE is handled by the local AshenAI API:

- Start: `GET /oauth/start` (internal bearer authentication required).
- Callback: `GET /oauth/callback` (public HTTPS callback from OpenRouter).
- Credential storage: local `user_keys` and multi-key credential tables in SQLite, encrypted with `MASTER_KEY`.

Register this callback with the OpenRouter OAuth flow:

```
https://<assigned-wispbyte-subdomain>/oauth/callback
```

Set `GATEWAY_AUTH_SECRET` to a long random value. It authenticates bot-to-local-API calls for OAuth start and key-management operations. It is not a Cloudflare Worker secret and must never be exposed to browser code, Discord messages, or logs.

The bot calls the local API over loopback using Wispbyte's `PORT` (or `API_PORT`). The browser is redirected to OpenRouter and OpenRouter returns to the public same-host callback. The callback stores the encrypted key in the same SQLite database.

## 4. Provider keys and privacy

- Each user can save up to five keys per provider.
- Existing encrypted `user_keys` rows are copied into the multi-key table without decrypting or changing their ciphertext.
- Chat, image generation and Great Sage TTS can rotate to another eligible key when an upstream request fails before a result is delivered.
- A streamed chat answer is never restarted after partial output.
- Keys are encrypted with AES-256-GCM and bound to the user/provider identity.
- Personal keys are never silently shared with another user.
- `/revoke`, OAuth disconnect and privacy deletion remove the matching multi-key records as well as legacy rows.

**Never rotate or replace `MASTER_KEY` during migration.** If the key changes, existing encrypted provider credentials and dashboard OAuth tokens cannot be decrypted. Back up `/data/ashen.db` and the exact `MASTER_KEY` separately before deployment.

## 5. Release verification

After deploying to Wispbyte:

1. Verify `GET /healthz` and `GET /readyz`.
2. Complete Discord login and verify `GET /api/v1/me`.
3. Add and remove personal provider keys from the dashboard.
4. Save multiple keys for one provider and verify failover using controlled invalid/rate-limited test credentials.
5. Complete OpenRouter OAuth and confirm the key is visible as a connected provider without exposing its value.
6. Verify image generation and Great Sage TTS.
7. Restart the service and verify the database, OAuth sessions and encrypted credentials remain usable.
8. Only after these checks pass, retire legacy Cloudflare relay/OAuth resources and the old external gateway service.

A green CI run is not proof of live Discord, OAuth, provider or persistent-volume operation.

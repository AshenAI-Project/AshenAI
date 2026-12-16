# Dashboard Discord OAuth deployment

The bot repository now contains the first Discord OAuth and read-only dashboard API slice:
- Authorization Code flow with PKCE S256 and one-time state.
- State verifier stored server-side and consumed once.
- Opaque random session cookies; only SHA-256 token hashes are stored in SQLite.
- HttpOnly, Secure, SameSite=None, host-only cookies.
- `GET /api/v1/me` returns the authenticated Discord profile and CSRF token.
- `GET /api/v1/dashboard/overview` returns per-user provider/model settings, daily and seven-day usage aggregates, and safe key metadata.
- `GET /api/v1/dashboard/keys` returns saved-key metadata only; secret values are never returned.
- `POST /api/v1/logout` requires the CSRF token and revokes the session.
- CORS is credentialed and restricted to configured dashboard origins.

## Required Wispbyte environment

Keep the existing Discord bot token separate from OAuth credentials.

- `DISCORD_CLIENT_ID`: Discord Application ID.
- `DISCORD_CLIENT_SECRET`: OAuth2 Client Secret (secret; never commit it).
- `DASHBOARD_API_BASE_URL`: public HTTPS origin for this API, without a trailing slash.
- `DISCORD_OAUTH_REDIRECT_URI`: exact HTTPS callback URL, normally `<DASHBOARD_API_BASE_URL>/auth/discord/callback`.
- `DASHBOARD_WEB_ORIGIN`: dashboard site origin, currently `https://ashenai-website.pages.dev`.
- `DASHBOARD_ORIGINS`: comma-separated allowed browser origins; include the dashboard origin.

## Discord Developer Portal

Add the exact value of `DISCORD_OAUTH_REDIRECT_URI` under OAuth2 > Redirects. The OAuth scope required by this flow is `identify`.

## Not enabled yet

Do not enable the login button or claim production-ready login until the bot API has a public HTTPS route to Wispbyte and the callback has been registered in Discord. The current Wispbyte API listens on its allocated TCP port; the raw HTTP server address is not a safe OAuth callback. The Cloudflare account currently has no active DNS zones and no existing tunnels, so a custom HTTPS hostname cannot yet be provisioned from the connected account. The Cloudflare OpenRouter OAuth Worker is a separate service and must not be mistaken for the Discord callback proxy.

## Remaining work

- Establish and verify a public HTTPS route from Cloudflare to the Wispbyte API.
- Configure the API base URL and exact callback URI in Wispbyte.
- Register that callback URI in Discord Developer Portal.
- Add profile/avatar response and dashboard account endpoints with per-user authorization.
- Replace remaining sample dashboard data with API-backed loading, empty, and error states. The website currently shows a connection banner, disables unfinished controls, and wires the overview usage/key sections when an API base URL is configured.
- Add automated tests for OAuth state replay, PKCE, cookie flags, CSRF, session expiry/revocation, CORS, and cross-user isolation.
- Run deployment smoke tests against the live bot without exposing credentials.

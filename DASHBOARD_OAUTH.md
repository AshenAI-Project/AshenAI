# AshenAI dashboard Discord OAuth deployment

The dashboard frontend is hosted at https://ashenai-website.pages.dev. Its API
runs alongside the Discord bot on Wispbyte. A dedicated Cloudflare Worker
provides the stable HTTPS API origin:

https://ashenai-dashboard-api-proxy.master-russel159.workers.dev

## Domain-free transport

Wispbyte starts a Cloudflare Quick Tunnel to its local API listener on port
9002. The tunnel creates a temporary HTTPS hostname. At startup, AshenAI sends
that hostname to the authenticated internal endpoint on the existing dashboard
proxy Worker. The Worker stores the current origin in its private KV namespace
and forwards requests through the HTTPS tunnel.

The public API hostname remains stable even when Wispbyte restarts and the
Quick Tunnel receives a new temporary hostname. The tunnel URL is never placed
in the browser or committed to the repository. The Worker update endpoint
requires the shared TUNNEL_UPDATE_SECRET.

Quick Tunnels are a domain-free convenience suitable for this deployment, but
they do not provide a custom hostname or production SLA. If the tunnel process
is unavailable, the dashboard API temporarily returns an upstream error and
automatically reconnects when the bot restarts or the tunnel recovers.

## Wispbyte environment

The bot needs these values:
- DASHBOARD_API_BASE_URL=https://ashenai-dashboard-api-proxy.master-russel159.workers.dev
- DISCORD_OAUTH_REDIRECT_URI=https://ashenai-dashboard-api-proxy.master-russel159.workers.dev/auth/discord/callback
- DASHBOARD_WEB_ORIGIN=https://ashenai-website.pages.dev
- DASHBOARD_ORIGINS=https://ashenai-website.pages.dev,https://resheeruu.github.io
- TUNNEL_UPDATE_SECRET: existing secret, must match the Cloudflare Worker secret.

Do not expose or commit any secret values.

## Discord Developer Portal

Register this exact callback URL under Application > OAuth2 > Redirects:

https://ashenai-dashboard-api-proxy.master-russel159.workers.dev/auth/discord/callback

The OAuth scope required by this flow is identify. The existing Discord client
ID and client secret are already configured in Wispbyte; no new client is
required.

## Dashboard API behaviour

- Authorization Code flow with PKCE S256 and one-time state.
- State verifier stored server-side and consumed once.
- Opaque random session cookies; only SHA-256 token hashes are stored in SQLite.
- HttpOnly, Secure, SameSite=None, host-only cookies.
- GET /api/v1/me returns the authenticated Discord profile and CSRF token.
- GET /api/v1/dashboard/overview returns per-user provider/model settings,
  daily and seven-day usage aggregates, and safe key metadata.
- GET /api/v1/dashboard/keys returns saved-key metadata only; secret values are
  never returned.
- POST /api/v1/logout requires the CSRF token and revokes the session.
- CORS is credentialed and restricted to configured dashboard origins.

## Smoke checks

- GET /health on the Worker should return status: ok (proxy health endpoint).
- GET /auth/discord should redirect to Discord and set a short-lived state cookie.
- Complete OAuth in a browser and verify the session cookie is HttpOnly, Secure,
  SameSite=None and scoped to the Worker hostname.
- Verify /api/v1/me, dashboard overview, keys, settings and logout.
- Verify unapproved browser origins are rejected and no provider key is returned.

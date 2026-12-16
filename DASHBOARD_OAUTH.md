# AshenAI dashboard Discord OAuth deployment

The dashboard frontend is hosted at https://ashenai-website.pages.dev. The
browser uses same-origin routes on that hostname so the secure session cookie
remains first-party. Cloudflare Pages Functions forward /auth/* and /api/* to
the existing dashboard gateway Worker:

https://ashenai-dashboard-api-proxy.master-russel159.workers.dev

The gateway Worker forwards through an authenticated Cloudflare Quick Tunnel
to the Wispbyte bot API on port 9002.

## Domain-free transport

Wispbyte starts a Cloudflare Quick Tunnel to its local API listener. The tunnel
creates a temporary HTTPS hostname. At startup, AshenAI sends that hostname to
the authenticated internal endpoint on the existing dashboard proxy Worker.
The Worker stores the current origin in its private KV namespace and forwards
requests through the HTTPS tunnel.

The public browser API and OAuth callback stay on the stable Pages hostname.
The temporary trycloudflare.com hostname is never exposed to browser code or
registered as an OAuth callback. The Worker origin-update endpoint requires
the shared TUNNEL_UPDATE_SECRET.

Quick Tunnels are a domain-free convenience and do not provide a custom
hostname or production SLA. If the tunnel process is unavailable, the
dashboard API temporarily returns an upstream error and automatically
reconnects when the bot restarts or the tunnel recovers.

## Wispbyte environment

- DASHBOARD_API_BASE_URL=https://ashenai-website.pages.dev
- DISCORD_OAUTH_REDIRECT_URI=https://ashenai-website.pages.dev/auth/discord/callback
- DASHBOARD_WEB_ORIGIN=https://ashenai-website.pages.dev
- DASHBOARD_ORIGINS=https://ashenai-website.pages.dev
- TUNNEL_UPDATE_SECRET: existing secret, must match the Cloudflare Worker secret.

Do not expose or commit any secret values.

## Discord Developer Portal

Register this exact callback URL under Application > OAuth2 > Redirects:

https://ashenai-website.pages.dev/auth/discord/callback

The OAuth scopes required by this flow are identify and guilds. The dashboard stores Discord access and refresh tokens encrypted with the user's master-key-bound vault context. It refreshes access tokens server-side as needed and re-checks permissions on each server-management request. Tokens are never returned to the browser. Users must re-authorize once after this scope change. The existing Discord client
ID and client secret are already configured in Wispbyte; no new client is
required.

## Dashboard API behaviour

- Authorization Code flow with PKCE S256 and one-time state.
- State verifier stored server-side and consumed once.
- Opaque random session cookies; only SHA-256 token hashes are stored in SQLite.
- HttpOnly, Secure, SameSite=None, host-only cookies on the Pages hostname.
- GET /api/v1/me returns the authenticated Discord profile and CSRF token.
- GET /api/v1/dashboard/overview returns per-user provider/model settings,
  daily and seven-day usage aggregates, and safe key metadata.
- GET /api/v1/dashboard/keys returns saved-key metadata only; secret values are
  never returned.
- GET /api/v1/servers fetches the current Discord guild list and returns only guilds where the user has Manage Server/Administrator and AshenAI is installed.
- POST /api/v1/logout requires the CSRF token and revokes the session.
- POST /api/v1/dashboard/keys tests the submitted personal key before encrypting and saving it; DELETE revokes the saved connection.
- Dashboard provider requests use the separate dashboard runtime and never fall back to the global Discord key.
- CORS is credentialed and restricted to configured dashboard origins.

## Preview-only controls

The dashboard's remaining write controls, server settings, characters, privacy
operations and owner metrics are not fully wired. They remain disabled and
sample charts remain marked as preview content until authenticated backend
endpoints are implemented and tested.

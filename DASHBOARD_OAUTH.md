# AshenAI dashboard API gateway

The dashboard frontend is hosted at https://ashenai-website.pages.dev. The API
runs alongside the Discord bot on Wispbyte and is exposed through a dedicated
Cloudflare Worker hostname: ashenai-dashboard-api.<account-subdomain>.workers.dev.

## Transport and request handling

- Browser-to-Cloudflare traffic uses HTTPS.
- The Worker accepts only the fixed Discord OAuth and dashboard API routes.
- The Worker encrypts the complete dashboard request envelope with AES-256-GCM
  before forwarding it to the Wispbyte listener. Wispbyte decrypts the envelope,
  dispatches only the allow-listed handler, and encrypts the response.
- Cookies, OAuth codes, CSRF headers, and response Set-Cookie headers remain
  inside the authenticated encrypted envelope across the HTTP origin hop.
- The proxy key is stored only as a Cloudflare Worker secret and a Wispbyte
  environment variable; it must never be committed to Git.
- The backend retains Discord OAuth PKCE, one-time state, opaque session cookies,
  CSRF protection, and per-user data isolation.

## Wispbyte environment

Set the following values (do not expose secrets):
- DASHBOARD_API_BASE_URL=https://ashenai-dashboard-api.<account-subdomain>.workers.dev
- DISCORD_OAUTH_REDIRECT_URI=https://ashenai-dashboard-api.<account-subdomain>.workers.dev/auth/discord/callback
- DASHBOARD_WEB_ORIGIN=https://ashenai-website.pages.dev
- DASHBOARD_ORIGINS=https://ashenai-website.pages.dev
- DASHBOARD_PROXY_SECRET_B64=<same 32-byte base64url secret as Worker secret>

## Discord Developer Portal

Register the exact DISCORD_OAUTH_REDIRECT_URI in Application > OAuth2 > Redirects.
The required OAuth scope is identify.

## Smoke checks

- GET /health on the Worker should return status: ok.
- GET /auth/discord should redirect to Discord and set a short-lived state cookie.
- Complete OAuth in a browser and verify the session cookie is HttpOnly, Secure,
  SameSite=None and scoped to the Worker hostname.
- Verify /api/v1/me, dashboard overview, keys, settings and logout.
- Verify unapproved origins are rejected and no provider key is returned to the browser.

# Bifrost gateway setup

The repository includes a pinned Docker Compose deployment bundle in [`bifrost/`](../bifrost/README.md). Prefer that bundle for a repeatable deployment; this document explains the bot integration contract and acceptance checks.

AshenAI can call providers directly or through a separately hosted Bifrost gateway. Bifrost is optional: leave `BIFROST_URL` empty for direct-provider mode. The bot does not start or manage a Bifrost process.

## Architecture and credential boundaries

There is one AshenAI bot and one shared Bifrost gateway. Discord users do **not** need their own Bifrost URL or virtual key.

For each inference request, AshenAI sends:

- `x-bf-vk`: the dedicated AshenAI Bifrost virtual key. This authenticates the bot application to Bifrost governance.
- `Authorization: Bearer <provider-key>`: the selected user's own provider key, or the operator's optional global OpenRouter key for global free mode.
- `x-bf-direct-key: true`: tells Bifrost to use the request's provider key instead of a Bifrost-managed provider-key pool.

The virtual key and provider key are separate credentials. Never put a provider key in `BIFROST_VIRTUAL_KEY`. Register every provider that AshenAI can route to in Bifrost's `providers` map, but keep each provider's `keys` array empty. Together AI is registered as an OpenAI-compatible custom provider with its official base URL and only chat-completion operations enabled. This creates the provider configuration Bifrost needs for routing without storing a shared upstream credential. `allow_direct_keys: true` then lets each request bypass the empty registered-key pool and use only the provider key supplied by AshenAI. Do not add shared provider keys or cross-provider fallbacks for AshenAI's direct-key route. Bifrost must not substitute one Discord user's key for another user's request.

AshenAI's key selection is:

1. The user's OpenRouter OAuth credential, when connected and selected.
2. The user's saved provider BYOK key.
3. The operator's optional global OpenRouter key for users with no personal key, using `openrouter/free` and AshenAI's shared caps.

A rejected or exhausted personal key does **not** silently switch to the operator's key or another user's key. The current retry logic only tries eligible fallback models for the same selected provider before returning a safe error. Bifrost is a gateway, not a source of free quotas. OpenRouter's free route is available only through an eligible OpenRouter key; other providers require their own keys and are subject to their own limits.

## Bifrost configuration

This repository includes `bifrost/config.json` with the production security settings:

- `allow_direct_keys: true` — permits per-request provider keys.
- `providers` contains keyless registrations (`keys: []`) for OpenRouter, OpenAI, Anthropic, Groq, DeepSeek, Mistral, Cerebras and Gemini. Together is registered as a custom OpenAI-compatible provider at `https://api.together.xyz/v1`. These are provider registrations, not credential pools; the request's direct key is still supplied by AshenAI.
- `enforce_auth_on_inference: true` — requires a valid Bifrost virtual key on every inference request.
- `disable_content_logging: true` — stores operational metadata without prompt/response content.
- Per-request content logging overrides and object-storage retention are disabled.
- Dashboard authentication is enabled with credentials supplied through environment variables.
- `governance.auth_config.disable_auth_on_inference: true` — skips the dashboard username/password middleware on `/v1/*` inference routes. AshenAI sends the caller's upstream provider credential in `Authorization` (or `x-api-key` for Anthropic), not Bifrost dashboard credentials.
- This does **not** disable virtual-key governance. `client.enforce_auth_on_inference: true` independently requires and validates the `x-bf-vk` runtime key on every inference request, including native Anthropic routes. Keep both settings as shown in `bifrost/config.json`.
- Inference authentication is enforced separately by `client.enforce_auth_on_inference`; Bifrost requires a valid virtual key on inference routes, including native Anthropic routes.
- AshenAI sends the virtual key in `x-bf-vk` and the caller's provider credential in `Authorization` (OpenAI-compatible) or `x-api-key` (Anthropic), together with `x-bf-direct-key: true`. This keeps gateway identity separate from the user's provider credential.

Use the pinned Bifrost v2.9.1 image supplied by [`bifrost/docker-compose.yml`](../bifrost/docker-compose.yml). It is the latest release verified in the repository's deployment contract as of 17 December 2026. Upgrade deliberately after reviewing official release notes; do not use a floating `latest` tag. Official image: `maximhq/bifrost`.

### Required environment variables on the Bifrost host

Set these as secrets in the hosting platform, not in Git:

- `BIFROST_ENCRYPTION_KEY`: stable encryption key. Back it up securely; do not rotate it casually.
- `BIFROST_SETUP_TOKEN`: random bootstrap token to protect initial management setup.
- `BIFROST_ADMIN_USERNAME` and `BIFROST_ADMIN_PASSWORD`: strong dashboard credentials.

Keep Bifrost's `/app/data` directory on persistent storage. The OSS SQLite config/log stores are intended for a single Bifrost process using that persistent volume. Do not put provider API keys in Bifrost's `providers` config; keep the registered providers' `keys` arrays empty. AshenAI supplies each caller's key directly.

Example Docker deployment on a host that also runs AshenAI (bind to loopback; expose it only through a private network or authenticated TLS proxy when the bot is elsewhere):

```bash
mkdir -p bifrost-data
docker run -d --name ashenai-bifrost --restart unless-stopped \
  -p 127.0.0.1:8080:8080 \
  -v "$PWD/bifrost-data:/app/data" \
  -v "$PWD/bifrost/config.json:/app/data/config.json:ro" \
  -e BIFROST_ENCRYPTION_KEY="$BIFROST_ENCRYPTION_KEY" \
  -e BIFROST_SETUP_TOKEN="$BIFROST_SETUP_TOKEN" \
  -e BIFROST_ADMIN_USERNAME="$BIFROST_ADMIN_USERNAME" \
  -e BIFROST_ADMIN_PASSWORD="$BIFROST_ADMIN_PASSWORD" \
  maximhq/bifrost:v2.9.1
```

The host must provide the four environment variables before running the command. If the bot runs on another host, do not expose raw port 8080 publicly; use HTTPS with network restrictions.

### Create the AshenAI virtual key

After Bifrost starts:

1. Open the private Bifrost dashboard and complete the protected admin setup.
2. Create a dedicated virtual key named `ashenai-runtime`.
3. Restrict it to only the providers AshenAI supports and the models you intend to permit. Do not attach shared provider-key IDs; AshenAI sends the caller's key directly.
4. Set the virtual key's content logging to disabled as well.
5. Copy the generated virtual key into AshenAI's `BIFROST_VIRTUAL_KEY` secret.

The virtual key is not generated by this repository and must never be committed.

## Configure the AshenAI bot

Set these in the bot's hosting environment:

```dotenv
BIFROST_URL=https://your-private-bifrost-host
BIFROST_VIRTUAL_KEY=sk-bf-your-ashenai-runtime-key
# Optional: operator's own OpenRouter key for the capped openrouter/free route
OPENROUTER_API_KEY=
```

If `BIFROST_URL` is set but `BIFROST_VIRTUAL_KEY` is missing, AshenAI fails closed. Leave `BIFROST_URL` empty to use direct-provider mode.

## Verify before enabling for users

1. Check `GET /health` on the private Bifrost endpoint.
2. Confirm the provider appears in Bifrost's Model Providers list with zero stored keys. Send a test inference with all three headers: `x-bf-vk`, `Authorization: Bearer <your-test-provider-key>`, and `x-bf-direct-key: true`.
3. For OpenRouter free mode, use Bifrost model name `openrouter/openrouter/free` (Bifrost provider prefix + OpenRouter model ID).
4. Verify a missing/invalid virtual key is rejected.
5. Verify the Bifrost logs do not contain prompts or responses.
6. Configure two separate Discord test users with different provider keys and confirm each request is billed to the matching provider account.
7. Test streaming, 401/403, 402, 429 and 503 responses, daily caps, OAuth key priority, and the global free route.

Do not consider the integration live until these checks pass against the actual hosted Bifrost instance.


## Dashboard runtime isolation

The web dashboard is a separate runtime from Discord. Dashboard template assistance,
provider tests and future Playground requests must use only the authenticated
user's personal provider key. They must never resolve the operator's global
OpenRouter key or the Discord Bifrost virtual key.

When Bifrost is enabled, create a second virtual key named
`ashenai-dashboard`, with the same direct-key and no-content-logging restrictions
as the Discord runtime. Store it only as the bot environment secret
`DASHBOARD_BIFROST_VIRTUAL_KEY`. Dashboard requests fail closed if this key is
missing; they do not borrow `BIFROST_VIRTUAL_KEY`. Provider keys are sent per
request through direct-key passthrough and are not added to Bifrost's shared
provider-key pool. When Bifrost is disabled, dashboard provider tests call the
selected provider directly with the user's supplied key.

The dashboard's Anthropic BYOK probe uses Bifrost's native integration route
`/anthropic/v1/messages` with the user's `x-api-key`, `anthropic-version`,
`x-bf-direct-key: true`, and the dashboard-only `x-bf-vk`. OpenAI-compatible
providers use `/v1/chat/completions` and the provider/model form
`<provider>/<model>`. Regression tests cover both paths.

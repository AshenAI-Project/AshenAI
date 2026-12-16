# Bifrost gateway setup

AshenAI can call providers directly or through a separately hosted Bifrost gateway.
Set `BIFROST_URL` to enable Bifrost. The bot does not run a second gateway process.

## Required Bifrost security settings

In the Bifrost deployment configuration, enable both settings:

```json
{
  "client": {
    "allow_direct_keys": true,
    "enforce_auth_on_inference": true,
    "disable_content_logging": true
  }
}
```

- `allow_direct_keys` permits AshenAI to pass the selected user's provider key with `x-bf-direct-key: true`.
- `enforce_auth_on_inference` requires a Bifrost virtual key on inference requests.
- `disable_content_logging` prevents message content from being retained in Bifrost's own request log store.

Create a dedicated Bifrost virtual key for the AshenAI runtime. Allow only the providers AshenAI supports and the models it is intended to call. Store that virtual key as `BIFROST_VIRTUAL_KEY` in the AshenAI environment. Do not commit it to this repository.

Use HTTPS for a remotely reachable Bifrost instance. Keep the management API/dashboard private or protected by Bifrost dashboard authentication. Do not expose an unauthenticated public inference endpoint.

## Credential separation

For each inference request, AshenAI sends:

- `x-bf-vk`: the AshenAI runtime's Bifrost virtual key.
- `Authorization: Bearer <provider-key>`: the selected user's provider key, or the owner's global OpenRouter key for global free mode.
- `x-bf-direct-key: true`: tells Bifrost to use that request's provider key instead of a Bifrost-managed provider-key pool.

Bifrost's virtual key and the provider API key are separate credentials. Never put the provider key in `BIFROST_VIRTUAL_KEY`.

## Free-only and BYOK policy

AshenAI remains responsible for provider selection and free-only enforcement:

1. A user's connected OpenRouter OAuth credential takes priority for their OpenRouter selection.
2. Otherwise, an explicitly selected personal provider uses that user's saved BYOK key.
3. Users without a personal provider use the owner's `OPENROUTER_API_KEY` with `openrouter/free`.
4. OpenRouter models that are not marked free are redirected to the free route by AshenAI.
5. Do not configure Bifrost provider-key pools or cross-provider fallback rules for the AshenAI runtime. Bifrost fallback attempts can discard a caller's direct key and use a gateway-managed provider key instead, which would break strict credential isolation.

Bifrost does not create free provider quotas or combine unrelated free-tier accounts. The single-key global free route is OpenRouter's `openrouter/free`; other providers' free tiers require their own credentials and remain subject to their own limits.

## Environment

Set these values on the AshenAI bot:

```dotenv
BIFROST_URL=https://your-private-bifrost-host
BIFROST_VIRTUAL_KEY=sk-bf-your-runtime-virtual-key
OPENROUTER_API_KEY=your-global-openrouter-key
```

If `BIFROST_URL` is set but `BIFROST_VIRTUAL_KEY` is missing, AshenAI fails closed with a safe configuration error. Leave `BIFROST_URL` empty to use direct-provider mode.

## Deployment note

Run Bifrost as a separate service from the Discord bot unless the combined memory and CPU usage has been measured on the target host. Keep Bifrost's persistent data directory and encryption key stable across restarts. Pin the Bifrost image to a tested release rather than using a floating `latest` tag.

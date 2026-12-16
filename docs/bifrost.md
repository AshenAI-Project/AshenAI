# Bifrost gateway setup

AshenAI can call providers directly or through a separately hosted Bifrost gateway.
Set `BIFROST_URL` to enable Bifrost. The bot does not run a second gateway process.

## Required Bifrost security settings

Use a dedicated Bifrost deployment for AshenAI. The following example keeps the dashboard protected while requiring a virtual key on inference requests and allowing per-request provider credentials:

```json
{
  "governance": {
    "auth_config": {
      "is_enabled": true,
      "admin_username": "env.BIFROST_ADMIN_USERNAME",
      "admin_password": "env.BIFROST_ADMIN_PASSWORD",
      "disable_auth_on_inference": true
    }
  },
  "client": {
    "allow_direct_keys": true,
    "enforce_auth_on_inference": true,
    "disable_content_logging": true
  }
}
```

Important distinction:

- `client.enforce_auth_on_inference` requires an inference credential; the request's `x-bf-vk` supplies the Bifrost virtual key.
- `governance.auth_config.disable_auth_on_inference` skips the separate HTTP username/password auth check on inference routes. This is necessary because AshenAI uses `Authorization` for the caller's provider API key, not for Bifrost dashboard authentication.
- `client.allow_direct_keys` permits AshenAI to pass that provider key with `x-bf-direct-key: true`.
- `client.disable_content_logging` keeps request/response message content out of Bifrost's log store while preserving operational metadata.

Do not turn off virtual-key enforcement. Create a dedicated Bifrost virtual key for AshenAI, restrict it to the providers/models AshenAI is allowed to call, and store it as `BIFROST_VIRTUAL_KEY` in the bot environment. Never commit it to the repository.

Use HTTPS for a remotely reachable Bifrost instance. Keep the management API/dashboard private or protected by Bifrost dashboard authentication. Do not expose an unauthenticated public inference endpoint.

## Credential separation

For each inference request, AshenAI sends:

- `x-bf-vk`: the AshenAI runtime's Bifrost virtual key.
- `Authorization: Bearer <provider-key>`: the selected Discord user's provider key, or the owner's global OpenRouter key for global free mode.
- `x-bf-direct-key: true`: tells Bifrost to use that request's provider key instead of a Bifrost-managed provider-key pool.

The Bifrost virtual key and provider API key are separate credentials. Never put a provider key in `BIFROST_VIRTUAL_KEY`. Because the provider key is user-specific, do not configure Bifrost-managed provider-key pools or cross-provider fallback rules for this AshenAI path.

## Public bot BYOK policy

AshenAI is the public-facing service; users do not need their own Bifrost instance or Bifrost virtual key.

1. A user's connected OpenRouter OAuth credential takes priority for their OpenRouter selection.
2. Otherwise, AshenAI uses that Discord user's saved provider BYOK key, including a saved OpenRouter key in `openrouter/free` mode.
3. Users without a personal provider/key can use the operator's optional `OPENROUTER_API_KEY` through OpenRouter's `openrouter/free` route, subject to AshenAI's existing global caps.
4. If a personal provider is exhausted before a response starts, AshenAI may retry with that same user's own OpenRouter OAuth/key, then the operator's global OpenRouter free key if configured. The reply footer identifies the provider/model used.
5. A user's invalid personal key must not silently fall back to another user's key or a shared paid provider pool. AshenAI remains responsible for free-only model selection and usage limits.

Bifrost does not create free provider quotas or combine unrelated free-tier accounts. One OpenRouter key can access OpenRouter's eligible free route; other providers' free tiers require their own credentials and remain subject to their own limits.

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

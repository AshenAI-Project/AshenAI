# AshenAI Bifrost gateway

This directory contains the pinned, self-hosted Bifrost deployment definition used by AshenAI. Bifrost is a shared gateway; Discord users do not receive its URL or virtual keys. They supply their own provider keys through AshenAI.

## Deploy

Requirements: Docker Engine and the Docker Compose plugin, plus a host with persistent disk and enough memory for Bifrost and its SQLite stores.

1. From the repository root, enter this directory and copy the example: `cd bifrost && cp .env.example .env`.
2. Generate strong unique values for `BIFROST_ENCRYPTION_KEY`, `BIFROST_SETUP_TOKEN`, and `BIFROST_ADMIN_PASSWORD`. Keep the encryption key backed up securely; losing it can make encrypted Bifrost data unreadable.
   Example generators: `openssl rand -hex 32` for the encryption secret, `openssl rand -base64 32` for the setup token, and another independent `openssl rand -base64 36` value for the admin password. Paste the generated values into `.env` (do not reuse one value for multiple purposes).
3. Create the persistent directory and ensure the container's UID 1000 can write to it:
   ```bash
   mkdir -p data
   sudo chown -R 1000:1000 data
   ```
4. Start the pinned Bifrost image:
   ```bash
   docker compose up -d
   docker compose ps
   docker compose logs --tail=100 bifrost
   ```
5. Confirm health locally: `curl --fail http://127.0.0.1:8080/health`.
6. Open the Bifrost admin UI through a trusted local/private access path. Complete initial setup and create two separate virtual keys:
   - `ashenai-runtime` for Discord runtime.
   - `ashenai-dashboard` for authenticated dashboard BYOK.
7. For each key, allow only the providers/models AshenAI supports, disable content logging, and do not attach shared provider-key IDs or configure cross-provider key-pool fallbacks.
8. Set the matching bot environment values:
   - `BIFROST_URL` — private HTTPS endpoint, or `http://127.0.0.1:8080` only when the bot process shares this host/network namespace.
   - `BIFROST_VIRTUAL_KEY` — runtime virtual key.
   - `DASHBOARD_BIFROST_VIRTUAL_KEY` — dashboard virtual key.
9. Restart the bot only after the endpoint and keys have been verified.

The Compose port binds to loopback by default. If the bot runs on another host, set `BIFROST_BIND_ADDRESS` to the Bifrost host’s private interface IP (not `0.0.0.0` unless a firewall blocks every untrusted source), allow only the bot host through the firewall, and use private HTTPS. Never expose the admin/API port publicly without an authenticated TLS proxy. Set `BIFROST_URL` to the private HTTPS endpoint.

## Credential isolation

- The runtime virtual key authenticates AshenAI's Discord application to Bifrost governance.
- The dashboard virtual key is separate and is never substituted with the Discord key.
- Each request carries the provider key selected by AshenAI using Bifrost direct-key passthrough.
- Provider keys are not configured in Bifrost's shared provider pool.
- Dashboard AI uses only the authenticated user's saved key; it never uses the global Discord OpenRouter key.
- The optional global `openrouter/free` Discord route is still the operator's credential and remains subject to AshenAI's caps. Bifrost does not create free provider quota.

## Recovery

To stop Bifrost without deleting its data: `docker compose down`. Do not remove `./data` unless you intentionally want to erase Bifrost's persisted configuration and logs. Keep a secure backup of the encryption key and the persistent data directory.

## Version and references

The Compose file pins `maximhq/bifrost:v2.9.1`. Upgrade deliberately after reviewing release notes and rerunning AshenAI's Bifrost integration tests.

- Official release: https://github.com/maximhq/bifrost/releases
- Runtime contract: https://github.com/maximhq/bifrost/blob/dev/docs/deployment-guides/runtime-contract.mdx
- Virtual-key security: https://github.com/maximhq/bifrost/blob/dev/docs/features/governance/virtual-keys.mdx

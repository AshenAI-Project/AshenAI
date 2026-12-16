# AshenAI deployment guide

This guide describes the current repository configuration. It does not deploy anything by itself.

## Deployment safety

- Pull requests and normal pushes to `main` run verification and publish the Docker image, but do not deploy the OAuth Worker.
- The OAuth Worker is deployed only by manually starting `.github/workflows/deploy-worker.yml` with the `production` environment approved. Configure required reviewers on that GitHub environment if human approval is required.
- A Worker deployment replaces the live gateway. Before starting it, verify the required secrets, D1 migration state, callback URL, and rollback plan.

## 1. Wispbyte bot + backend API

The Wispbyte server follows `resheeruu/AshenAI`, branch `main`, repository root `/`, and deploys on pushes to `main`. Keep the startup entry point as `main.py` and requirements file as `requirements.txt`. The API is started by the bot process on the allocated `PORT`; if the host does not inject `PORT`, it defaults to `9002`. Do not start `gateway_oauth.py` as a second process on the same port. The OpenRouter OAuth Worker remains a separate Cloudflare service.

After a deploy, check the console for `AshenAI backend API listening on 0.0.0.0:<port>`, then test `GET /healthz` and `GET /readyz` on the Wispbyte server address. `/readyz` should become HTTP 200 after the bot connects to Discord. Do not configure the browser dashboard to call a plain HTTP IP address from an HTTPS page; attach a valid HTTPS custom domain or reverse proxy first. Wispbyte free servers may queue automatic deployments due to hourly deployment limits; verify the live commit in the Wispbyte GitHub tab before assuming the new API is running.

The public API currently provides health/readiness only. Dashboard account endpoints remain disabled until Discord OAuth client credentials, secure sessions, CSRF protection and user-level authorization have been configured and tested.

## 2. Discord bot environment

Set these in the bot host's private environment configuration:

| Variable | Required | Purpose |
| --- | --- | --- |
| `DISCORD_TOKEN` | Yes | Discord bot token |
| `MASTER_KEY` | Yes | Base64-encoded 32-byte key used for local AES-GCM credential encryption |
| `DB_PATH` | No | Defaults to `data/ashen.db`; use persistent storage |
| `OPENROUTER_OAUTH_GATEWAY_URL` | For OAuth | Public HTTPS URL of the Worker, e.g. `https://ashenai.<account-subdomain>.workers.dev` |
| `GATEWAY_AUTH_SECRET` | For OAuth | Must exactly match the Worker's `GATEWAY_AUTH_SECRET` secret |
| `OPENROUTER_API_KEY` | Optional | Operator-owned shared free-tier key; leave unset if not offering the shared route |
| `BIFROST_URL` and `BIFROST_VIRTUAL_KEY` | Optional | Only when using a separately deployed Bifrost gateway |

Generate a local bot master key with:

```bash
python scripts/gen_master_key.py
```

Do not reuse `MASTER_KEY` as either Worker secret. Back up the master key securely: losing it makes locally encrypted provider credentials undecryptable.

## 3. Cloudflare Worker configuration

The Worker is configured by `wrangler.toml`:

- Worker entry point: `worker_gateway.ts`
- KV binding: `KV_NAMESPACE`
- D1 binding: `DB_D1`
- Optional non-secret variable: `OPENROUTER_OAUTH_REDIRECT_URI`
- Optional non-secret variable: `OPENROUTER_OAUTH_SCOPE`

The KV and D1 resources are bindings in `wrangler.toml`; they are not Worker secrets. Do not try to create secrets named `KV_NAMESPACE` or `DB_D1`.

Set these three secrets in the Cloudflare Worker environment:

```bash
npx wrangler secret put OAUTH_SECRET
npx wrangler secret put MASTER_KEY_B64
npx wrangler secret put GATEWAY_AUTH_SECRET
```

- `OAUTH_SECRET` must be a base64-encoded 32-byte random value. It signs and verifies the short-lived OAuth state tickets.
- `MASTER_KEY_B64` must exactly match the bot's base64-encoded `MASTER_KEY`; the Worker needs it to decrypt the encrypted D1 credential before returning it to the authenticated bot.
- `GATEWAY_AUTH_SECRET` must be a long, random bearer secret. Configure the exact same value as the bot's `GATEWAY_AUTH_SECRET`.
- OpenRouter's current PKCE flow does not require an OAuth client ID or client secret. Do not follow old instructions that ask for those values.

If using a custom Worker domain, set `OPENROUTER_OAUTH_REDIRECT_URI` in the `[vars]` section of `wrangler.toml` to the exact HTTPS callback URL registered with OpenRouter, ending in `/oauth/callback`. Otherwise the Worker derives the callback URL from its request origin.

## 4. Initialize the D1 database

Before the first Worker deployment, apply the checked-in idempotent schema migration to the D1 database bound as `DB_D1`:

```bash
npx wrangler d1 execute ashenai-oauth-credentials --remote --file=migrations/20261207_oauth_credentials.sql
```

This is a remote database write. Run it only during an approved setup window, after confirming the target Cloudflare account and database. The migration uses `CREATE TABLE IF NOT EXISTS` and creates the `users`, `user_keys`, and `oauth_tickets` tables.

## 5. Deploying the Worker

The GitHub Actions workflow `.github/workflows/deploy-worker.yml` is manual-only (`workflow_dispatch`) and targets the `production` GitHub Environment. It requires repository secrets:

- `CLOUDFLARE_API_TOKEN`
- `CLOUDFLARE_ACCOUNT_ID`

For a deliberately approved manual deployment from a trusted checkout:

```bash
npm ci
npm run typecheck
npm test
npx wrangler deploy
```

Do not run the final command until the Worker secrets, KV/D1 bindings, callback URL, and rollback plan have been checked.

## 6. OAuth flow and credential deletion

1. A user chooses OpenRouter OAuth from `/setup`.
2. The bot calls `/oauth/start` using the bot-to-Worker bearer secret.
3. The Worker creates a short-lived, single-use state ticket and PKCE verifier in KV.
4. OpenRouter redirects to `/oauth/callback`; the Worker validates the ticket, exchanges the code, encrypts the returned key, and stores it in D1.
5. The bot retrieves the key server-to-server from `/oauth/key`; the key is never sent to Discord.

The bot's privacy deletion path calls the Worker DELETE endpoint to remove the user's remote OpenRouter credential. If the Worker is unavailable or the request is rejected, the bot reports that remote deletion could not be confirmed; local deletion does not imply remote deletion succeeded.

## 7. Docker deployment

The Docker image starts the bot directly with `python main.py`. It does not attempt to pull source code at runtime. Build and deploy a new image to update code.

The database path inside the image is `/data/ashen.db`; mount `/data` as persistent storage. Without a persistent volume, the database is lost when the container is replaced.

The Docker Hub workflow publishes `xykel/ashenai:latest` and a commit-tagged image on pushes to `main`. It requires the repository secret `DOCKER_HUB_TOKEN` and the configured Docker Hub username.

## 8. Post-deployment verification

After an approved deployment:

- Confirm the bot connects to Discord and syncs application commands.
- Verify `/setup`, `/chat`, `/model`, `/profile`, `/remind`, and `/privacy`.
- Test OpenRouter OAuth start, callback, key retrieval, and remote key deletion with a test account.
- Confirm a restart preserves SQLite data and that encrypted local keys still decrypt.
- Check Cloudflare Worker logs and bot logs for errors without logging tokens, authorization codes, or secret values.

A green CI run is necessary but does not prove live Discord, Cloudflare secrets, OpenRouter registration, or persistent-volume configuration are correct.

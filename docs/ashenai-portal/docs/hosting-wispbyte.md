# Wispbyte hosting and deployment reference

## 1. Production topology

Production is intentionally consolidated on Wispbyte. The official origin is `https://ashenai.freesrv.com`. The Python process runs the Discord bot, aiohttp web/API server, static public website, dashboard and OAuth callback routes. Bind the web server to `0.0.0.0` and the allocated primary application port; do not hardcode a private port in public documentation.

Wispbyte server subdomains are distinct from Wispbyte's separate Websites/static-hosting product. AshenAI's production hostname must be the server subdomain routed to the application's primary port. Do not create another Pages/Worker relay or move the production dashboard to a second host.

## 2. Public URL map

| URL | Function |
|---|---|
| `https://ashenai.freesrv.com/` | Public website |
| `/dashboard/` | Authenticated dashboard frontend |
| `/healthz` | Process/bot/gateway health |
| `/readyz` | Readiness; HTTP 503 while bot not ready |
| `/api/v1` | API metadata/capabilities |
| `/auth/discord` | Begin Discord OAuth login |
| `/auth/discord/callback` | OAuth callback |

## 3. Environment configuration

The exact names below are read by current configuration and/or deployment code. Configure values only in Wispbyte's environment manager or another approved secret store. This handbook intentionally does not include values.

### Core runtime

- `DISCORD_TOKEN` — Discord bot token.
- `DISCORD_CLIENT_ID`, `DISCORD_CLIENT_SECRET` — Discord OAuth application credentials where required.
- `MASTER_KEY` — base64-encoded 32-byte encryption key. Generate with `python scripts/gen_master_key.py`; keep a secure independent backup.
- `DB_PATH` — SQLite database path; production commonly uses the persistent data mount.
- `SINGLE_HOST_MODE=1` — enables same-process website/API/OAuth deployment and disables the legacy dashboard relay.

### Public origin and OAuth

- `PUBLIC_BASE_URL`
- `DASHBOARD_API_BASE_URL`
- `DASHBOARD_WEB_ORIGIN`
- `DASHBOARD_ORIGINS`
- `DISCORD_OAUTH_REDIRECT_URI`

For the current production origin these are configured around `https://ashenai.freesrv.com`; the callback path is `/auth/discord/callback`. Keep the exact redirect URI synchronized with the Discord Developer Portal. Do not put client secrets in frontend JavaScript.

### Optional provider and policy settings

- `CLOUDFLARE_ACCOUNT_ID`, `CLOUDFLARE_API_TOKEN` — operator image-provider fallback configuration.
- `DEEPGRAM_API_KEY` — operator voice-provider fallback configuration.
- `OPENROUTER_API_KEY` — optional shared Discord free route; never a dashboard fallback.
- `DAILY_REQUEST_CAP`, `DAILY_TOKEN_CAP`, `MAX_PARALLEL`, `REQUEST_TIMEOUT`, `MAX_INPUT_CHARS` — application request policy.
- `OPENROUTER_GLOBAL_REQUEST_CAP`, `OPENROUTER_GLOBAL_TOKEN_CAP`, `OPENROUTER_GLOBAL_CONCURRENT` — shared route policy.
- `STARTER_ENABLED`, `STARTER_URL`, `STARTER_KEY`, `STARTER_PER_USER_DAILY`, `STARTER_GLOBAL_DAILY`, `STARTER_MODEL`, `STARTER_HISTORY`, `STARTER_MAX_INPUT` — optional starter service policy; disabled by default in current config.
- `OWNER_ID`, `DEV_GUILD_ID` — owner/development-guild configuration.

Always inspect `core/config.py` and `.env.example` on the current branch before adding or removing settings. This list is not a substitute for the exact live Wispbyte environment inventory.

## 4. Website bundle lifecycle

At startup, `core/site_runtime.py` fingerprints the public files in the bundled `website/` directory, copies only allow-listed assets into a temporary staging directory and atomically swaps the staged site. The content fingerprint is recorded after a successful refresh. If staging fails and a last-known-good site exists, the old site remains in place. No network fetch, external repository pin or archive extraction is involved.

A website-source change is not necessarily visible until the Wispbyte app starts and the local bundle fingerprint refresh runs. Verify the live page content after deployment; do not claim deployment solely because a PR merged.

## 5. Persistence and storage

- SQLite database path is controlled by `DB_PATH`; production data commonly lives under `/data`.
- The data mount may be read-only for application website staging; the website bundle is staged beside the application under the application-managed site directory unless overridden by `ASHENAI_SITE_DIR`.
- Do not delete, move, replace or initialize over the production database during ordinary deployments.
- Back up the SQLite database using the project's supported backup process and separately preserve the matching master key.
- Never include `.env`, database files, backups or credentials in a public documentation commit.

## 6. Deploy process

1. Merge reviewed changes to the intended `main` branch only after CI passes.
2. Inspect Wispbyte's GitHub deploy history for repository, branch, folder, commit and status.
3. If a Free plan requires manual power-on/restart, the account owner must do this in the Wispbyte panel. Do not assume an AI tool can start a Free server.
4. Wait for the application to start and website bundle staging to complete.
5. Verify `/healthz`, `/readyz`, home, commands, status, guides, privacy, terms, dashboard, OAuth and API metadata.
6. Test an actual Discord command and authenticated OAuth flow when credentials and test account are available.
7. Preserve the previous known-good deployment and data until acceptance passes.

## 7. Host boundaries

Do not use Wispbyte console commands/output for routine checks. Prefer status, deploy history, environment names (never values), file metadata, public HTTP health checks and redacted application logs. Do not expose internal IPs, allocated port numbers, server IDs or private account identifiers in public documentation.


## Wispbyte snapshots and recovery limits

Wispbyte's Free-plan help currently describes off-node snapshots every 14 days and retention of only the latest snapshot. Treat this as a provider-level recovery convenience, not a complete backup strategy:

- Download the current snapshot from the Wispbyte panel before a major release or destructive operation.
- A snapshot restore replaces the server's files. Never restore over production without an isolated recovery rehearsal and explicit owner approval.
- Keep a separate encrypted backup of the SQLite database and the exact existing MASTER_KEY. The database backup helper uses SQLite's online backup API; do not copy a live database file directly while WAL writes are active.
- Verify the actual production DB path and persistent mount before enabling any backup automation. The documented path is /data/ashen.db; do not change it as part of routine deployment.
- A restore must include the matching MASTER_KEY. A different key makes previously encrypted provider credentials unreadable.
- The project does not currently have a verified automated off-host backup destination or a completed restore drill.

Wispbyte deployment is push-triggered and may be held by its hourly deployment limit. A queued deployment is not a successful deployment; confirm the live commit and health endpoints after the queue completes.

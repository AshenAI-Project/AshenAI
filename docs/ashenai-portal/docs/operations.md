# AshenAI operations, maintenance and recovery

## 1. Monitoring order

1. Open `https://ashenai.freesrv.com/healthz` for process, bot and gateway health.
2. Open `https://ashenai.freesrv.com/readyz` for readiness. A 503 indicates the application is not ready to serve the full bot-dependent workload.
3. Open the public status page and key website pages.
4. Inspect Wispbyte server status and GitHub deployment history: deployed repository, branch, commit and result.
5. Inspect redacted application logs for startup failures, gateway errors and extension loading problems.
6. Run a low-cost Discord command and, when available, a real dashboard OAuth sign-in test.

Do not use console commands/output as a routine diagnostic source. Do not publish internal server identifiers, IPs or allocated ports.

## 2. Release workflow

### Before merge

- Review the diff and ensure it targets the intended AshenAI repository and `main` branch.
- Run `python -m unittest discover -s tests -v`.
- Run any project-specific static/type checks and Docker build used by CI.
- Confirm no `.env`, tokens, credentials, database, backup, generated cache or private user data is staged.
- Update tests and docs for new commands, routes, environment variables and data migrations.

### Deploy

- Merge only after required CI is green.
- Check Wispbyte GitHub deploy history for the exact merged commit and success state.
- If a Free plan requires a manual start/restart, the owner operates it through the Wispbyte panel. Do not assume an AI integration can start a Free server.
- Website bundle changes are fetched during app startup; verify the updated content after the startup refresh.

### Acceptance

- `/healthz` and `/readyz` are correct.
- Home, commands, status, guides, privacy, terms and dashboard render without stale placeholders.
- Dashboard signed-out state clearly offers Discord sign-in.
- Complete an actual Discord OAuth login and test authenticated read and mutation paths with a controlled test account.
- Verify Discord bot online and run representative commands.
- Test personal provider key flow; ensure the dashboard does not fall back to global credentials.
- Verify a failed provider key is not silently saved or substituted.
- Confirm persistence survives an app restart.

## 3. Database and key backups

- Identify the live `DB_PATH` from the deployment configuration; never assume the default local path is the production path.
- Use the project's backup script/process and a consistent SQLite backup method. Avoid copying a live database file naively while writes are in progress.
- Keep backup copies access-controlled and encrypted at rest.
- Back up the exact `MASTER_KEY` separately in a password manager or secure secret vault. Do not put it in the same folder/archive as the DB backup.
- Record backup timestamp, application commit, DB schema version and restore-test result without recording secrets.
- Perform periodic restore drills against a separate test database.

A database backup without its matching master key may preserve records but cannot decrypt stored provider credentials. A master key without the database does not restore application state. Both must be protected.

## 4. Restore principles

1. Confirm the incident and stop further destructive actions.
2. Preserve the current DB and deployment state for forensic review.
3. Select a known-good backup and its matching master key version.
4. Restore into an isolated path first and run integrity/schema checks.
5. Confirm encrypted credential decryption using a controlled test account/provider, without printing the key.
6. Obtain approval before replacing production data.
7. Restore service and run the full acceptance checklist.

Never delete the live database to solve a website or frontend problem. Website static assets are staged separately from persistent SQLite data.

## 5. Troubleshooting matrix

| Symptom | Likely cause | Safe response |
|---|---|---|
| Site shows old content | Website commit refresh not run yet or bundle download failed | Check pinned commit and startup refresh logs; restart only with approval; recheck visible content. |
| Health OK, readiness not ready | Discord bot not connected | Check Discord token validity, intents, gateway connectivity and extension startup. |
| Bot online, website unavailable | aiohttp bind/port or site staging failure | Check Wispbyte allocated port binding, deploy status and static bundle availability. |
| OAuth redirect error | Redirect URI mismatch or client config | Compare exact configured callback and Discord Developer Portal registration; do not expose client secret. |
| Dashboard 401 | Signed-out/expired session | Sign in again; verify cookie and OAuth callback. |
| Dashboard 403 | CSRF or authorization failure | Refresh session; verify CSRF token and Discord permissions. |
| Provider 401/403 | Invalid/revoked API key | Reconnect through private setup flow. |
| Provider 402 | Billing/credit issue | Check provider account billing. |
| Provider 404 | Model unavailable/incorrect name | Select a model listed for that provider. |
| Provider 429 | Provider quota/rate limit | Wait, reduce request rate or select an eligible alternative. |
| Provider 5xx/timeout | Provider or network issue | Check gateway health and retry policy; avoid retry storms. |
| Media request denied after allowance | Shared per-user daily allowance exhausted | Wait for reset or connect personal provider credentials. |
| SQLite errors | Wrong path, permissions, full disk or corruption | Verify persistent mount and free space; preserve DB before repair. |

## 6. Maintenance cadence

- Every release: tests, secret scan, deploy commit verification and live smoke test.
- Weekly: review dependency/security alerts, deploy failures, error trends and storage headroom.
- Monthly: test DB + master-key restore, review provider quotas/pricing, remove obsolete environment variables only after code/reference checks.
- Quarterly: verify OAuth registration, Discord permissions, Wispbyte network protection and incident escalation contacts.

## 7. Change-control rules

- Do not delete legacy hosting resources until Wispbyte replacement acceptance is complete and owner-approved.
- Do not move the database or change its path without a migration and restore plan.
- Do not rotate the master key without a re-encryption plan and tested backup.
- Do not restart or stop the Free server without explicit owner approval.
- Do not change production secrets by pasting values into chat.
- Keep website source repo and bot fallback copy synchronized according to the pinned-commit process.

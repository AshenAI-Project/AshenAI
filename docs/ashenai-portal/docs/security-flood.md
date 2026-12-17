# Security, flood control and incident response

## 1. Scope and terminology

“Flood” here means traffic/request flooding and abusive use: slash-command spam, message bursts, concurrent AI requests, provider quota exhaustion, repeated media generation, credential probing, webhook/message bursts and denial-of-service conditions. This document separates controls visible in application code from infrastructure protections that must be confirmed with Wispbyte or Discord.

## 2. Threat model

| Threat | Impact | Controls / response |
|---|---|---|
| User command spam | Bot/API workload and provider spend | Discord command cooldowns, per-user daily caps, bounded concurrency and clear retry messages. |
| AI request flood | Provider quota/cost exhaustion | Per-user request/token limits, global route caps, concurrency controls, input limits and timeout policy. |
| Shared media abuse | Exhaust shared image/TTS budget | Per-user/day reservation cap; refund eligible failed reservations; use personal key for personal provider quota. |
| Provider 429/5xx storm | Latency and cascading retries | Status classification, retry only eligible cases, bounded concurrency/circuit/health behavior, user-safe errors. |
| Credential theft | Account takeover/provider spend | Private setup modal, encrypted-at-rest credentials, user-bound encryption, log redaction, rotation/revocation. |
| OAuth CSRF/session abuse | Dashboard account compromise | Authorization Code + PKCE, state/verifier checks, opaque server-side sessions, CSRF token on mutations. |
| Unauthorized server changes | Discord server disruption | Re-check Discord Manage Server permission and bot guild membership at action time. |
| Input abuse/prompt injection | Unwanted content/tool behavior | Input bounds, feature-specific authorization, safe tool validation and minimal privilege. |
| Network DDoS / volumetric flood | Host bandwidth or service availability | Requires Wispbyte network/edge protections and operational escalation; application limits alone cannot stop traffic before it reaches the host. |

## 3. Application controls observed in source

Values below are code defaults or explicit feature limits, not guaranteed effective production values if environment configuration overrides them.

- `DAILY_REQUEST_CAP`: default 50 requests per user/day.
- `DAILY_TOKEN_CAP`: default 100,000 tokens per user/day.
- `MAX_PARALLEL`: default 3; configuration clamps to at least 1.
- `REQUEST_TIMEOUT`: default 60 seconds.
- `MAX_INPUT_CHARS`: default 4,000 characters, capped in config at 4,000.
- `OPENROUTER_GLOBAL_REQUEST_CAP`: default 100.
- `OPENROUTER_GLOBAL_TOKEN_CAP`: default 50,000.
- `OPENROUTER_GLOBAL_CONCURRENT`: default 10.
- `STARTER_ENABLED`: disabled by default; starter per-user/global daily caps are separately configurable.
- `/imagine`: user cooldown is one use per 45 seconds in the current media cog.
- Shared image and voice allowance: media cog reserves up to 10 shared uses per user/service/day; personal credentials use the user's own provider quota instead.
- Slash-command cooldowns are applied to selected commands; inspect the command decorator for the exact live cooldown rather than assuming every command has one.
- Discord's own API rate limits also apply. Never bypass Discord rate limits with aggressive retries.

## 4. What these controls do not prove

- A Python semaphore or daily quota does not mitigate volumetric network DDoS.
- A user-level cooldown does not protect a route that has no cooldown or authentication.
- Provider-side quotas do not protect AshenAI's web process from inbound floods.
- Wispbyte bandwidth, connection, packet filtering, edge DDoS mitigation and abuse response are host-level properties; this repository alone cannot confirm their current settings.
- A healthy `/healthz` response does not prove provider availability, OAuth correctness or every Discord command works.

Before public launch or a major traffic increase, confirm with Wispbyte: network DDoS protection scope, ingress request/connection limits, bandwidth policy, resource ceilings, restart behavior, log retention, abuse escalation path and whether an upstream reverse proxy/WAF exists. Do not invent a WAF or claim protection that is not verified.

## 5. Flood response playbook

### A. Suspected command spam

1. Identify affected command, user/guild/channel scope and time window using redacted logs/usage counters.
2. Check whether the command has a cooldown and whether daily limits are being enforced.
3. Temporarily disable or restrict the affected feature through a supported configuration/permission path; do not patch production data manually.
4. Preserve relevant timestamps and error categories, not raw API keys or unnecessary message content.
5. Restore gradually and verify normal users can use the command.

### B. Provider quota or 429 storm

1. Distinguish provider 429 from AshenAI's own limit response.
2. Stop retry amplification; use only documented eligible fallback and bounded retry policy.
3. Check provider account quota/model availability and credential validity.
4. Notify users with a safe temporary-unavailable message; do not reveal upstream raw response bodies.
5. Re-enable traffic gradually after provider recovery.

### C. CPU, memory or host saturation

1. Check Wispbyte status/deploy state and public health endpoints.
2. Determine whether the Discord bot, web API or both are degraded.
3. Reduce expensive feature traffic using supported app-level controls; avoid unbounded worker/task creation.
4. Escalate network-level flood conditions to Wispbyte; application code cannot absorb an upstream bandwidth attack.
5. Restart only when necessary and with the account owner's approval; on Free plans, the owner may need to operate the panel.

### D. Credential exposure

1. Revoke/rotate the exposed provider key, Discord token or OAuth secret at its issuer.
2. Update the corresponding Wispbyte secret without copying its value into chat or logs.
3. If the encryption master key may be compromised, treat all stored credentials encrypted under it as exposed; plan controlled re-encryption/rotation with a tested backup.
4. Review access and logs, notify affected users where required, and document the incident without reproducing secrets.

### E. Suspected database corruption or data loss

1. Stop writes if safe to do so and preserve a copy of the affected database.
2. Identify the exact `DB_PATH` and mounted volume before recovery.
3. Restore to a separate test copy first; verify schema, row counts and encryption-key compatibility.
4. Only replace production data after explicit approval and a verified backup.

## 6. Security invariants

- Secrets live only in Wispbyte environment settings or approved secret storage.
- `MASTER_KEY` is 32 random bytes encoded as base64; keep it separate from DB backups.
- A lost master key makes existing encrypted provider credentials unreadable.
- Provider credentials and OAuth tokens are encrypted at rest; user keys are user-bound.
- Dashboard sessions are opaque and server-side; mutations require CSRF protection.
- Dashboard AI never silently uses the bot's global shared route.
- User-facing errors must not contain provider raw bodies or credentials.
- Logs must redact key-like strings and authorization headers.
- No private keys, tokens, database backups, server identifiers or internal IP/port details in docs.

## 7. Security review checklist

- [ ] Every public mutating route has authentication and authorization appropriate to its operation.
- [ ] CSRF validation covers browser-session mutations.
- [ ] Discord permissions are checked at action time, not only at login.
- [ ] Provider credential lookup is scoped to the requesting user.
- [ ] Global/shared provider use has explicit caps and auditability.
- [ ] Timeouts, bounded concurrency and input limits are configured.
- [ ] Retry loops are bounded and respect upstream rate limits.
- [ ] Logs redact keys, bearer tokens and OAuth secrets.
- [ ] Database and master-key backups are separately recoverable.
- [ ] Wispbyte network DDoS controls are confirmed with the host, not assumed.

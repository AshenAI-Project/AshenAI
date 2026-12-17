# AshenAI architecture and end-to-end flow

## 1. System boundaries

AshenAI is a Python application built around discord.py, aiohttp, SQLite and a native in-process AI gateway. On the production Wispbyte deployment, `SINGLE_HOST_MODE=1` makes one application origin serve the website, dashboard API and OAuth callback routes alongside the Discord bot process. The gateway is a Python module in that process, not a separately deployed service.

The authoritative website source lives in [resheeruu/ashenai-website](https://github.com/resheeruu/ashenai-website). The bot repository pins an exact website commit in `core/site_runtime.py`, downloads the public archive during startup, extracts an allow-listed set of public assets and stages them atomically. The bot repo's `website/` directory is the offline fallback. Cloudflare Pages automatic deployment was disabled as part of the single-host decision; existing legacy project/resources were retained, not deleted.

## 2. Logical components

| Component | Responsibility |
|---|---|
| `main.py` | Dependency checks, logging redaction, Discord bot lifecycle, extension loading, aiohttp startup and background tasks. |
| `bot/commands.py` | Core slash commands, provider setup, model selection, chat entry points and context actions. |
| `bot/community.py` | Character workflows, lore, channel persona, QOTD, server onboarding and community tools. |
| `bot/chat.py` | Conversation orchestration, history, streaming output, response controls and usage recording. |
| Feature cogs | Games, quizzes, reminders, media, code helpers, privacy, notes, profiles and other feature domains. |
| `core/config.py` | Environment configuration and defaults. |
| `core/db.py` | SQLite schema and asynchronous data access. |
| `core/vault.py` / credentials | AES-256-GCM encryption and credential handling. |
| `core/gateway.py` | Direct provider adapters, retries, error normalization, concurrency/health/circuit logic. |
| `bot/api.py` | Same-process web/API surface, health, readiness, OAuth and dashboard endpoints. |
| `core/site_runtime.py` | Pinned website download, safe extraction, atomic swap and fallback. |

## 3. Discord chat flow

1. A user invokes a slash command, mentions the bot, replies, or sends a supported DM/message.
2. The command/listener validates the interaction and applicable server/channel policy.
3. AshenAI determines the user, conversation scope, selected provider/model and request history.
4. Credential policy selects the user's personal credential first. Shared/global routes are used only for explicitly eligible features and are capped. A failed personal credential is not silently replaced by an operator credential.
5. The native gateway sends the request directly to the provider API, parses streaming chunks, classifies upstream errors and retries/fails over only where policy permits.
6. The response is streamed/split for Discord, interactive controls are attached, and usage/status is recorded.
7. Errors returned to users are safe summaries; raw upstream bodies and credentials should not be exposed.

## 4. Dashboard flow

1. Browser loads static dashboard assets from the AshenAI Wispbyte origin.
2. User starts Discord OAuth Authorization Code + PKCE.
3. The callback validates OAuth state/verifier and creates an opaque server-side session.
4. Browser requests identity and dashboard data with the session cookie; mutation requests include the session CSRF token.
5. Server re-checks Discord identity, guild membership and current Manage Server permission before server-side actions.
6. Dashboard AI calls use only the signed-in user's saved provider credentials. They do not fall back to the Discord bot's global OpenRouter route.
7. Provider keys and OAuth tokens are encrypted at rest; session cookies are opaque and server-side sessions are stored as hashes.

## 5. Media flow

- Image generation is exposed through `/imagine` and the Imagine section of `/setup`. The current source describes Cloudflare Workers AI, Zhipu CogView and AI Horde adapters.
- Speech generation is exposed through `/speak` and the Voice section of `/setup`. The product requirement is one consistent masculine Great Sage identity; the repository README describes Zeus as the current speaker identity, with Deepgram Aura-2 default and Cloudflare Aura-1 compatibility path. These are distinct backends and should not be described as acoustically identical without audition/verification.
- Personal media credentials take precedence. Shared/environment defaults are policy-limited. Shared image/voice usage is reserved per user/day and refunded on eligible failures.
- Video generation is explicitly out of scope.

## 6. Data domains

SQLite holds user preferences, encrypted provider credentials, OAuth tokens/state/session records, usage counters, conversation history, reminders, notes, characters, server settings, templates and related application state. Exact tables evolve with migrations; inspect `core/db.py` before schema changes. The production database path is configured by `DB_PATH` and is commonly on the persistent Wispbyte data mount. Do not infer that every feature stores message content: usage insights are designed around counts/metrics, while conversation history is a separate feature and retention-controlled.

## 7. Failure domains

| Symptom | Likely domain | First checks |
|---|---|---|
| Website unavailable | host/process/static staging | Wispbyte deploy status, `/healthz`, website bundle marker/logs |
| Website works, bot not ready | Discord gateway/login/intents | `/readyz`, bot logs, token validity, Discord status |
| Bot works, dashboard login fails | OAuth configuration/callback/session | exact redirect URI, OAuth app settings, state/cookie behavior |
| Dashboard loads but provider fails | user credential/provider/model/quota | user key status, provider docs, model availability and upstream status |
| All provider calls slow | local concurrency/network/provider incidents | gateway timeouts, concurrency, provider health, Wispbyte capacity |
| Data missing after deploy | persistence/mount/path mismatch | `DB_PATH`, mount and permissions; stop writes before recovery |

## 8. Architecture invariants

- One production host: Wispbyte.
- One process hosts Discord and same-origin website/API in single-host mode.
- Native AshenAI gateway; no Bifrost.
- No external Pages/Worker relay required for production dashboard/API.
- Persistent SQLite data remains on its configured persistent mount.
- Website fallback remains synchronized with the authoritative site source.
- No secret values in Git, logs, screenshots or documentation.

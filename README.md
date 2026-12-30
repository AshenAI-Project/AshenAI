# AshenAI

A free Discord AI bot with personal BYOK and an optional capped global OpenRouter free route. One bot, many providers (OpenAI, Anthropic, Google, Groq, DeepSeek, Mistral and more). Personal provider requests use the requesting user's own API key; the optional global free route uses the operator's OpenRouter key and shared limits.

**Public project identity:** AshenAI is maintained by **xykel**, a public maintainer alias. The alias is a pseudonym, not a registered company or legal entity. Personal home-address and private contact details are intentionally not published in this repository. Any identity or contact disclosure required by applicable law will be handled through the appropriate private/legal channel; see the [Privacy Notice](website/privacy.html) and [legal readiness checklist](docs/LEGAL_COMPLIANCE_READINESS.md).

## Contributors

Thanks to everyone who contributes to AshenAI.

<!-- ALL-CONTRIBUTORS-LIST:START -->
<!-- ALL-CONTRIBUTORS-LIST:END -->

**Stack:** Python (discord.py) + SQLite + AshenAI · Runs on Termux, Docker or any VPS.

## What it does

**Chat**

- **`/settings panel`** — one private hub for AI identity, chat providers/models, image generation, and Great Sage voice settings; choose models, connect/test keys, reuse saved credentials for model changes, and explicitly replace or remove keys. Use `/settings keys` for primary/backup credential management.
- **`/chat`, `/ask`, @mention, reply, DMs** — streaming replies that grow live, remembered per channel, split cleanly across messages (code blocks stay intact).
- **Buttons** — Regenerate, Shorter, Continue, Delete under every answer.
- **`/ask`** — ask a one-shot question; invoke without a question to open private conversation controls and model options.
- **`/reset`** — privately clear your conversation history for the current channel.
- **`/compare`** — compare your current model with a second exact provider/model. Both routes use the existing billing-consent and token-budget safeguards; paid or unverified models require exact-model approval.
- **`/settings model` `/settings provider` `/settings keys` `/settings identity` `/settings voice` `/settings personality set` `/settings style` `/settings language` `/settings profile` `/settings personalize`** — switch models and providers, privately manage and rotate saved keys, selectable Great Sage-default or named custom identities with editable instructions, reply length and reply language. Identity is independent of provider, model and voice.
- **Automatic billing-safe routing** — FREE, CONDITIONAL FREE, PAID and UNVERIFIED labels with exact per-model consent. Automatic fallback to paid/unverified models is off by default and requires a separate `/settings budget paid_auto_failover:true` opt-in plus approval of the exact model through `/settings consent`.

**People and servers**

- **Characters** — `/character create`, `/character say`, `/character publish`, and `/character install` manage and share characters; `/character moderation list|approve|remove` is reserved for bot-owner review of shared characters and reports.
- **`/server panel`** — open the private server center and guided setup. Configure channel restrictions with `/server allowhere` and `/server allowanywhere`, automatic threads with `/server autothread`, shared lore with `/server lore set/clear`, channel style with `/server channelpersona set/clear`, daily questions with `/server qotd set/off`, and credential safety with `/server keyguard`.

**Study, games and fun (no AI cost unless noted)**

- **`/quiz`** — five-minute multiple-choice quizzes with A–D buttons, scoring, auto-advance and auto-delete; `count` selects **1–5** questions.
- **`ash <action> [@target / text]`** — reaction GIFs from `nekos.best`, case-insensitive; `ash help` lists all **78** actions: every nekos.best GIF category (`hug`, `pat`, `kiss`, `cuddle`, `dance`, `smug`, `cry`, `slap`, `bonk`, `poke`, `happy`, `laugh`, …) plus friendly aliases (`snuggle`, `pats`, `boop`, `greet`, `kill`, `bully`, `insult`, `lewd`, `grin`, `thinking`, …). Example: `ash hug @friend / hi`. Ember replies with a minimal GIF card; webhook persona delivery reuses one webhook per channel with normal reply fallback.
- **`/memory`** — one private center to save and review personal notes and recurring reminders that survive a restart.
- **Moderation** — `/mod panel` opens the private command center; `/mod warn`, `/mod timeout`, `/mod untimeout`, `/mod kick`, `/mod ban`, `/mod unban`, `/mod purge`, `/mod slowmode`, `/mod history` and `/mod logs` cover actions and case history. Each subcommand keeps its Discord permission checks and member-role hierarchy safeguards.

- **`/arena` `/leaderboard` `/toolbox` `/server qotd`** — side-by-side model battles the server votes on, points, one-shot fun prompts and a daily question.

**Media** — `/imagine` generates images through fal.ai FLUX Schnell, Cloudflare Workers AI, Zhipu CogView, or the AI Horde community queue. `/speak` uses the configured voice route; Great Sage is the default voice identity and Deepgram Flux Cliff (`flux-cliff-en`) is the current default voice model. Speech uses normalized loudness and speech-text pause normalization. The default speed is 1.00x; users can privately choose a supported speed with `/settings voice` without changing their AI identity or provider/model selection. Use `/settings panel` → **Image Generation** for image keys and `/settings panel` → **Great Sage Voice** to test and save your own encrypted Deepgram API key, or use the owner-only shared-default option. Personal keys take priority and shared use remains capped per user/day. Environment-configured Deepgram keys remain supported as a fallback. Video generation is intentionally out of scope.

**Code help** — `/explain-error`, `/review`, `/regex`, `/sql` open a modal and answer with the coder personality.

**Usage and money**

- **`/usage` `/insights` `/ownerstats` `/topmodels` `/settings budget` `/settings retention`** — daily limits, per-model stats, streaks and tips (counts only, never message text), a monthly token budget, per-request output-token cap, and data-retention controls. Missing provider token reports are estimated conservatively; this is not a currency-denominated spending guarantee.

**Web dashboard**

- **My AI Providers** — connect personal provider credentials, review per-model billing labels and consent, manage backup keys, inspect model catalogs, quota signals, credential health and fallback alternatives. Paid and unverified routes require exact-model consent.
- **Usage Insights** — private dashboard Playground and Template Studio request analytics, daily breakdowns and provider-reported token totals. It excludes Discord inference and does not estimate provider charges.
- **Template Marketplace / Studio and My Servers** — server setup and template workflows are authenticated to the signed-in Discord account. Dashboard AI inference uses the user's own saved credentials; the operator's global OpenRouter route is Discord-only.

**Privacy controls** — `/privacy` (see and export what is stored, delete it), `/settings revoke`, `/deletedata`, `/export`, `/server keyguard` (removes messages that look like pasted API keys).

**Right-click actions** — Summarize / Translate any message (only you see the answer).

## Quick start

```bash
git clone https://github.com/AshenAI-Project/AshenAI.git
cd AshenAI
pip install -r requirements.txt

cp .env.example .env
python scripts/gen_master_key.py        # paste the output into .env as MASTER_KEY=
# then fill in DISCORD_TOKEN (and optionally DEV_GUILD_ID, OWNER_ID)

python -m unittest discover -s tests -v # run the tests first — no network needed
python main.py
```

You need a bot application from the [Discord Developer Portal](https://discord.com/developers/applications) with the **Message Content Intent** enabled. Full step-by-step setup is in the deployment guide that ships with this project.

**Documentation:** start with [the documentation index](docs/INDEX.md) and [the repository/system map](docs/PROJECT_MAP.md).

### Built-in AI gateway

Every AI request goes through AshenAI's in-process gateway. It connects directly to native provider APIs and manages adapters, encrypted credentials, request limits, retries, per-credential circuit breakers, health metrics and safe failover. Dashboard AI connections use each user's own provider credentials; the shared global OpenRouter route is reserved for Discord. No external gateway service or sidecar is required.

## Folder layout

```
ashenai/
├── main.py                 entry point: dependency check, bot, extension loading
├── requirements.txt
├── .env.example            copy to .env and fill in
├── .dockerignore           keeps .env and data/ out of built images
├── run.sh                  auto-restart loop for Termux
├── Dockerfile
├── bot/
│   ├── chat.py             answer flow, streaming, buttons
│   ├── commands.py         core slash commands, menus, @mention, context menus
│   ├── community.py        characters, lore, channel personas, daily question, setup wizard
│   ├── games.py            legacy trivia, arena model battles, leaderboard
│   ├── reminders.py        persistent reminder storage and background scheduler
│   ├── memory_center.py    /memory notes and reminders command center
│   └── <feature>.py        thin extension entry points for feature cogs
│                           (quiz, code_helper, style, personality, profiles, privacy)
├── core/
│   ├── config.py           reads .env
│   ├── vault.py            key encryption (AES-256-GCM)
│   ├── db.py               SQLite schema and async wrapper
│   ├── history.py          conversation memory
│   ├── limits.py           daily caps and the monthly token budget
│   ├── personalities.py    system prompts
│   ├── gateway.py          built-in provider routing, retries and health
│   ├── sse.py              parses streamed replies
│   ├── splitter.py         code-block-safe message splitting
│   ├── insights.py         usage insights (counts only)
│   ├── charts.py           tiny SVG charts
│   ├── keyguard.py         spots pasted API keys
│   ├── models.py           model catalog behind /settings model autocomplete
│   └── qotd.py trivia.py toolbox.py
├── scripts/                gen_master_key.py, backup.py
├── tests/                  test_core.py, test_release03.py, test_wiring.py
├── website/                the public site — see below
└── data/                   ashen.db appears here (never committed)
```

**How extensions work.** Each feature ships as a thin module with an `async def setup(bot)` that adds its cog, and the cog itself lives in `<feature>_cog.py`. `main.py` loads them all in `setup_hook`. If you add a feature and forget to load it, `tests/test_wiring.py` fails.

## Website

`website/` is the authoritative public website and dashboard source, merged into this repository. Wispbyte serves the bot, aiohttp API, OAuth callbacks, dashboard and website from one origin: https://ashenai.freesrv.com/. At startup, `core/site_runtime.py` stages the bundled website files locally; no second Git repository, remote website archive, Pages Function, Worker relay or separate database is required.

```bash
cd website
python3 -m http.server 8000    # open http://localhost:8000
```

The `website/` directory contains the authoritative public pages and assets. It is no longer a fallback copy. Update its public pages, dashboard assets and guides in the same pull request as any related backend/API changes. Run `python3 website/scripts/check_site.py` before merging.

### Authenticated dashboard

The dashboard is served by the same AshenAI application as the Discord bot when `SINGLE_HOST_MODE=1`. It exposes Discord OAuth/PKCE login, opaque server-side sessions, CSRF-protected mutations, account overview, personal provider-key management (up to five encrypted keys per provider), a personal-key-only Playground, manageable-server discovery, persisted server settings, template workflows, marketplace engagement, and installation rollback. The dashboard AI runtime uses only the signed-in user's saved provider credentials; it never falls back to the Discord bot's global free key. Set `PUBLIC_BASE_URL`, `DASHBOARD_API_BASE_URL`, and `DASHBOARD_WEB_ORIGIN` to the same Wispbyte HTTPS origin. No Cloudflare relay Worker or external OAuth gateway is required. Live Discord/settings provider checks are still required after deployment. See `DASHBOARD_OAUTH.md` and `DEPLOYMENT_INSTRUCTIONS.md`.

## Tests

```bash
python -m unittest discover -s tests -v
```

Offline Python regression suite; no Discord connection or external API keys required:

- **`test_core.py`** — encryption round-trips, wrong-user decryption blocked, tampering detected, stream parsers (OpenAI and Anthropic styles), code-block-safe splitting, key-shaped text detection, SVG charts, usage insights, per-user history isolation, daily limits, retention, ciphertext-only database, and the streaming-to-Discord splitter wiring.
- **`test_release03.py`** — system-prompt precedence, toolbox prompts, the daily question, trivia parsing, expiry cleanup.
- **`test_wiring.py`** — every Python file compiles, every extension in `main.py` loads, every command the README promises is registered, every modal opens with its input boxes, and the personality builder saves and lists correctly.

## Security rules (read this)

- **`.env` is gitignored and docker-ignored — never commit it, never bake it into an image.** It holds your bot token and `MASTER_KEY`.
- `MASTER_KEY` encrypts every user's API key. Lose it and all saved keys are unreadable; leak it together with the database and every key is exposed. Back it up in a password manager, separately from database backups.
- The database stores only ciphertext for keys. Keys are decrypted in memory for one request, then dropped.
- Daily caps (50 requests / 100,000 tokens per user per day, configurable) protect users from surprise provider bills.
- Personal BYOK requests use only the requesting user's credential. The optional global OpenRouter route uses the operator's key and shared caps; it is not silently substituted after a personal key fails.
- The operator-owned Discord route is permanently free-only. Defaults are 100 requests and 50,000 token-budget units per UTC day, with 10 concurrent requests. Owners can change request/token caps live with `/set_global_request_limit` and `/set_global_token_limit`; output is capped to 2,048 tokens or the remaining budget. Personal BYOK and dashboard requests are excluded.

## Backend API (Wispbyte / VPS)

The aiohttp API runs in the same Python process as the Discord bot. In `SINGLE_HOST_MODE=1`, it serves the static website, dashboard API and OAuth callbacks on Wispbyte's allocated port, with the legacy relay disabled. Browser CORS is restricted to the configured same-host origin and explicitly allowed origins.

- `GET /healthz` — process health and bot-ready indicator.
- `GET /readyz` — readiness; returns HTTP 503 until the Discord bot is connected.
- `GET /api/v1` — API version and capability summary.
- `GET /auth/discord` and `GET /auth/discord/callback` — Discord OAuth Authorization Code + PKCE.
- `GET /api/v1/me` and `POST /api/v1/logout` — authenticated identity, CSRF token and session logout.
- `/api/v1/dashboard/*` — account overview, saved-key metadata, personal-key Playground, provider credential save/delete, AI template suggestions and account settings.
- `/api/v1/servers/*` — manageable server discovery, server settings, template installation preview/apply/history and rollback.
- `/api/v1/templates/*` — private template CRUD, Discord template import, community submission, version history, reviews, favorites, reports and creator notifications.
- `/api/v1/owner/templates/*` — owner-only submission review and report moderation.

Dashboard sessions use opaque random cookies stored as hashes in SQLite. OAuth tokens and provider keys are encrypted at rest; mutating dashboard requests require the session's CSRF token. Server mutations re-check the user's current Discord Manage Server permission and AshenAI's guild membership. Dashboard AI uses the user's own saved provider key only. The optional global OpenRouter free route remains a Discord runtime feature and is not a dashboard fallback.

In single-host mode, the browser, website, dashboard API, Discord OAuth and OpenRouter OAuth all use the same Wispbyte HTTPS origin. CORS is limited to that configured origin and any explicitly listed `DASHBOARD_ORIGINS`. The legacy Pages/Worker relay is disabled and is not required by this architecture.

## Continuous integration

- **`tests.yml`** runs the unit suite on every push and pull request.
- **`docker.yml`** builds the image and pushes it to Docker Hub as `xykel/ashenai` (needs the `DOCKER_HUB_TOKEN` secret).
- OpenRouter OAuth is handled by the local AshenAI API and stored in the same encrypted SQLite database.

## Status

Automated CI runs the Python unit suite and TypeScript checks. A green CI run does not verify live Discord, provider credentials, OAuth registration, or persistent storage.

## Provider guides

AshenAI works with personal provider API keys and a limited operator-managed OpenRouter free-only fallback for eligible Discord requests. The separate shared starter backend is disabled by default and is not currently offered. These selected guides explain how to create a key and connect it through `/settings panel` for AI chat, image, or Great Sage voice providers. Provider and model discovery refreshes automatically in the background; `/settings panel` provides one category-driven hub for AI chat, image, and Great Sage voice connections, with saved connections marked **Already set up**. The Dashboard is the full discovery catalog. Models are labelled individually as FREE, CONDITIONAL FREE, PAID or UNVERIFIED. Conditional Free routes require account-tier confirmation; paid and unverified routes require consent for the exact model. AshenAI never silently falls back to a paid model. Personal free routing uses OpenRouter's explicit `openrouter/free` route and `:free` variants. Provider prices and limits change; verify current terms with each provider.

| Provider                                     | Quick start                               |
| -------------------------------------------- | ----------------------------------------- |
| [OpenRouter](website/guides/openrouter.html) | Multiple models; check current pricing     |
| [Groq](website/guides/groq.html)             | Hosted models; check current limits |
| [Gemini](website/guides/gemini.html)         | Google AI Studio; check current access and terms    |
| [Cerebras](website/guides/cerebras.html)     | Hosted inference; check current access and pricing     |
| [Mistral](website/guides/mistral.html)       | Mistral models; check current access and pricing |

See the [Provider guides](website/guides/index.html) hub page for the full set.

## Discord visual assets

AshenAI uses the official ember logo from `website/brand/` (mirrored to `assets/ashenai-logo.png` for bot embeds, `/settings panel`), nine bundled provider logos, 83 static interface emoji, and 31 animated expression emoji. Provider logos are synced as application emoji using a versioned cache; only logos actually bundled in `bot/assets/provider_logos` are considered, so missing optional providers do not trigger repeated uploads. The original `website/ashenai-assets.zip` remains the source pack for the static `ai_*` interface emoji. During Docker builds and on non-Docker startup, the bot prepares those assets, stages the animated expression GIFs under distinct `ai_animated_*` names, and syncs the combined pack in the background. `core.icons.expression("happy", "🙂")` returns the uploaded animated expression when available and otherwise uses the supplied fallback. If Discord credentials, permissions, or assets are unavailable, Unicode fallbacks remain active. To prepare assets locally, run `python scripts/extract_discord_assets.py website/ashenai-assets.zip` and then `python scripts/upload_emojis.py bot/assets/discord-emoji --essentials` (or omit `--essentials` to upload all recognized emoji).

## Emoji / icon cleanup

- Replaced 🔥 data-URI favicons on `privacy.html`, `terms.html`, `status.html`, `commands.html` with the hexagon/ember brand SVG (`brand/ashenai-icon-512.svg`).
- Replaced the 9 emoji `<h2>` headers in `commands.html` (🔑💬🎭🎲⚔️📊🛡️❓) with plain-text equivalents.
- Dashboard pages now use the brand SVG icon in the sidebar logo and status indicator dots instead of emoji.

## Known gaps, tracked rather than hidden:

- The built-in gateway requires provider API credentials but no separate gateway host or service. Set `GATEWAY_AUTH_SECRET` only if enabling the local OpenRouter OAuth route.
- Image generation and text-to-speech are implemented as optional commands. Users can connect their own image/voice credentials in `/settings panel` and manage speaking speed in `/settings voice`; the operator can configure shared Cloudflare image and Deepgram voice defaults. Live provider generation still requires a production smoke test, and provider free quotas/prices can change. Video generation is intentionally out of scope.
- The Docker image is immutable and starts `python main.py` directly. Rebuild and redeploy the image to update code; mount `/data` persistently for SQLite.
- Hosting/domain for og:image absolutization, `#welcome`/#`faq` lines, legal second-person review remain with the user.


## License

AshenAI is licensed under the [Apache License, Version 2.0](LICENSE). See the license text for permissions, conditions, patent terms and limitations. Third-party dependencies, provider services and bundled assets may be subject to separate terms; see their respective notices and licenses.

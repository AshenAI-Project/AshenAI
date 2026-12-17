# AshenAI

A free Discord AI bot with personal BYOK and an optional capped global OpenRouter free route. One bot, many providers (OpenAI, Anthropic, Google, Groq, DeepSeek, Mistral and more). Personal provider requests use the requesting user's own API key; the optional global free route uses the operator's OpenRouter key and shared limits.

**Stack:** Python (discord.py) + SQLite + optional [Bifrost](https://docs.getbifrost.ai) gateway · Runs on Termux, Docker or any VPS.

## What it does

**Chat**

- **`/setup`** — private key window: pick a provider, paste your key and model. The key is tested before it is saved, then stored encrypted (AES-256-GCM).
- **`/chat`, `/ask`, @mention, reply, DMs** — streaming replies that grow live, remembered per channel, split cleanly across messages (code blocks stay intact).
- **Buttons** — Regenerate, Shorter, Continue, Delete under every answer.
- **`/compare`** — ask two models the same question side by side.
- **`/model` `/provider` `/personality` `/style` `/language` `/reset`** — switch model, switch provider, four personality presets plus your own custom prompt, reply length and reply language.

**People and servers**

- **Characters** — `/character create`, `/character say`, plus `/character publish` and `/character install` to share a character by code; replies appear through a webhook under the character's name and avatar.
- **`/lore` `/channelpersona` `/allowhere` `/autothread` `/serversetup`** — server context the bot always knows, a style for one channel, a channel restriction, auto-created threads and the admin setup wizard.
- **`/catchup`** — summarize recent channel messages, admin only, with an estimate and a Confirm button before anything leaves your key.

**Study, games and fun (no AI cost unless noted)**

- **`/quiz` `/trivia`** — unified five-minute multiple-choice quizzes with A–D buttons, scoring, auto-advance and auto-delete; `/trivia` can omit the topic, and `count` selects **1–5** questions.
- **`ash <action> [@target / text]`** — reaction GIFs from `nekos.best`, case-insensitive; `ash help` lists all **78** actions: every nekos.best GIF category (`hug`, `pat`, `kiss`, `cuddle`, `dance`, `smug`, `cry`, `slap`, `bonk`, `poke`, `happy`, `laugh`, …) plus friendly aliases (`snuggle`, `pats`, `boop`, `greet`, `kill`, `bully`, `insult`, `lewd`, `grin`, `thinking`, …). Example: `ash hug @friend / hi`. Ember replies with a minimal GIF card; webhook persona delivery reuses one webhook per channel with normal reply fallback.
- **`/remind` `/reminders`** — reminders that survive a restart.
- **`/remember` `/notes`** — personal notes, optionally folded into your system prompt.
- **`/arena` `/leaderboard` `/toolbox` `/qotd`** — side-by-side model battles the server votes on, points, one-shot fun prompts and a daily question.

**Media** — `/imagine` generates images through Cloudflare Workers AI, Zhipu CogView, or the AI Horde free queue. `/speak` creates an MP3 with one fixed masculine Great Sage voice (Deepgram Aura-2 Zeus); voice selection is intentionally disabled for consistency. Use `/setup` → **Imagine** or **Voice** to test and save your own encrypted API credentials. Your personal key takes priority. The bot owner also gets a **Set Shared Default** action in `/setup` to test and save an encrypted provider key for everyone; shared credentials have a per-user daily cap. Environment-configured Cloudflare image and Deepgram voice keys remain supported as fallback defaults. Video generation is intentionally out of scope.

**Code help** — `/explain-error`, `/review`, `/regex`, `/sql` open a modal and answer with the coder personality.

**Usage and money**

- **`/usage` `/insights` `/ownerstats` `/topmodels` `/budget` `/retention`** — daily limits, per-model stats, streaks and tips (counts only, never message text), plus a monthly token budget and a data-retention window.

**Privacy controls** — `/privacy` (see and export what is stored, delete it), `/revoke`, `/deletedata`, `/export`, `/keyguard` (removes messages that look like pasted API keys).

**Right-click actions** — Summarize / Translate any message (only you see the answer).

## Quick start

```bash
git clone https://github.com/resheeruu/AshenAI.git
cd AshenAI
pip install -r requirements.txt

cp .env.example .env
python scripts/gen_master_key.py        # paste the output into .env as MASTER_KEY=
# then fill in DISCORD_TOKEN (and optionally DEV_GUILD_ID, OWNER_ID)

python -m unittest discover -s tests -v # run the tests first — no network needed
python main.py
```

You need a bot application from the [Discord Developer Portal](https://discord.com/developers/applications) with the **Message Content Intent** enabled. Full step-by-step setup (including Bifrost and Termux) is in the complete build guide that ships with this project.

### Bifrost or direct mode?

|           | Bifrost mode | Direct mode |
| --------- | ------------ | ----------- |
| Setting | `BIFROST_URL=https://your-private-bifrost-host` plus `BIFROST_VIRTUAL_KEY` | `BIFROST_URL=` (empty) |
| Credentials | Per-request caller key via direct-key passthrough | Per-request caller key |
| Processes | Bot + separately hosted Bifrost | Bot only |

Bifrost is optional. If enabled, use the hardened `bifrost/config.json`, require a dedicated virtual key, disable content logging, protect the dashboard, and keep its data directory persistent. See the [Bifrost deployment bundle](bifrost/README.md) for the pinned Docker Compose service and secret template, plus [Bifrost integration and verification](docs/bifrost.md). Do not put users' provider keys into Bifrost's shared provider-key pool.

## Folder layout

```
ashenai/
├── main.py                 entry point: dependency check, bot, extension loading
├── requirements.txt
├── .env.example            copy to .env and fill in
├── .dockerignore           keeps .env and data/ out of built images
├── run.sh                  auto-restart loop for Termux
├── Dockerfile
├── bifrost/               pinned Bifrost Compose deployment + config + setup guide
├── bot/
│   ├── chat.py             answer flow, streaming, buttons
│   ├── commands.py         core slash commands, menus, @mention, context menus
│   ├── community.py        characters, lore, channel personas, daily question, setup wizard
│   ├── games.py            legacy trivia, arena model battles, leaderboard
│   ├── reminders.py        /remind and /reminders with a background scheduler
│   └── <feature>.py        thin extension entry point that loads <feature>_cog.py
│                           (quiz, code_helper, notes, style, personality, profiles, privacy)
├── core/
│   ├── config.py           reads .env
│   ├── vault.py            key encryption (AES-256-GCM)
│   ├── db.py               SQLite schema and async wrapper
│   ├── history.py          conversation memory
│   ├── limits.py           daily caps and the monthly token budget
│   ├── personalities.py    system prompts
│   ├── gateway.py          talks to Bifrost or providers
│   ├── sse.py              parses streamed replies
│   ├── splitter.py         code-block-safe message splitting
│   ├── insights.py         usage insights (counts only)
│   ├── charts.py           tiny SVG charts
│   ├── keyguard.py         spots pasted API keys
│   ├── models.py           model catalog behind /model autocomplete
│   └── qotd.py trivia.py toolbox.py
├── scripts/                gen_master_key.py, backup.py
├── tests/                  test_core.py, test_release03.py, test_wiring.py
├── website/                the public site — see below
└── data/                   ashen.db appears here (never committed)
```

**How extensions work.** Each feature ships as a thin module with an `async def setup(bot)` that adds its cog, and the cog itself lives in `<feature>_cog.py`. `main.py` loads them all in `setup_hook`. If you add a feature and forget to load it, `tests/test_wiring.py` fails.

## Website

`website/` holds the public site: landing page, privacy notice, terms, commands list and status page. It is plain HTML and CSS — no build step, no framework, no external requests.

```bash
cd website
python3 -m http.server 8000    # open http://localhost:8000
```

The invite and support links are already filled in; if either changes, edit the href attributes in `index.html` — there is no build step. The same files are mirrored in the [ashenai-website](https://github.com/resheeruu/ashenai-website) repository.

### Authenticated dashboard

The unified dashboard is deployed at https://ashenai-website.pages.dev/dashboard/. The backend API is implemented in the bot runtime and exposes Discord OAuth/PKCE login, opaque server-side sessions, CSRF-protected mutations, account overview, personal provider-key management, a personal-key-only Playground, manageable-server discovery, persisted server settings, template CRUD/import/install workflows, version history, community publishing and owner review, marketplace engagement, creator notifications, and installation rollback. The dashboard AI runtime uses only the signed-in user's saved provider credential; it never falls back to the Discord bot's global free key. The website frontend is deployed, but full production operation still depends on the bot runtime being updated, the authenticated relay/Worker origin being healthy, and live OAuth/Discord checks passing. See `DASHBOARD_OAUTH.md`, `DEPLOYMENT_INSTRUCTIONS.md`, and the companion website repository's `DASHBOARD_STATUS.md`.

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

## Backend API (Wispbyte / VPS)

The aiohttp API runs in the same Python process as the Discord bot. It provides health/readiness endpoints and the authenticated dashboard API; it is not a separate service process. When the authenticated dashboard relay is enabled, the API is forced to loopback and the relay is the intended access path. Without relay mode, configure the listener deliberately and protect it at the network edge.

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

The dashboard's browser-facing Pages Functions proxy requests to the configured dashboard gateway. The current deployment uses a Cloudflare Worker relay and a Wispbyte-hosted bot API. Verify the Worker origin and relay health before enabling authenticated access; a successful static Pages deployment alone does not verify the API path.

## Continuous integration

- **`tests.yml`** runs the unit suite on every push and pull request.
- **`docker.yml`** builds the image and pushes it to Docker Hub as `xykel/ashenai` (needs the `DOCKER_HUB_TOKEN` secret).
- The OAuth Worker deploys from GitHub Actions. Bifrost is a separate service and is not provisioned by these workflows.

## Status

Automated CI runs the Python unit suite and Cloudflare Worker typecheck/tests. A green CI run does not verify live Discord, Cloudflare secrets, OpenRouter OAuth registration, Bifrost provisioning, or persistent storage.

## Provider guides

AshenAI works with your own API key. These guides walk you through getting a free or low-cost key from popular providers, then connecting it with `/setup`.

| Provider                                     | Quick start                               |
| -------------------------------------------- | ----------------------------------------- |
| [OpenRouter](website/guides/openrouter.html) | One key for many models, free options     |
| [Groq](website/guides/groq.html)             | Fast open models with free daily requests |
| [Gemini](website/guides/gemini.html)         | Google AI Studio keys with a free tier    |
| [Cerebras](website/guides/cerebras.html)     | Fast open models on Cerebras hardware     |
| [Mistral](website/guides/mistral.html)       | Mistral models with a free developer tier |

See the [Provider guides](website/guides/index.html) hub page for the full set.

## Discord visual assets

AshenAI uses the official ember logo from `website/brand/` (mirrored to `assets/ashenai-logo.png` for bot embeds and `/setup`), nine bundled provider logos, 83 static interface emoji, and 31 animated expression emoji. Provider logos are synced as application emoji using a versioned cache; only logos actually bundled in `bot/assets/provider_logos` are considered, so missing optional providers do not trigger repeated uploads. The original `website/ashenai-assets.zip` remains the source pack for the static `ai_*` interface emoji. During Docker builds and on non-Docker startup, the bot prepares those assets, stages the animated expression GIFs under distinct `ai_animated_*` names, and syncs the combined pack in the background. `core.icons.expression("happy", "🙂")` returns the uploaded animated expression when available and otherwise uses the supplied fallback. If Discord credentials, permissions, or assets are unavailable, Unicode fallbacks remain active. To prepare assets locally, run `python scripts/extract_discord_assets.py website/ashenai-assets.zip` and then `python scripts/upload_emojis.py bot/assets/discord-emoji --essentials` (or omit `--essentials` to upload all recognized emoji).

## Emoji / icon cleanup

- Replaced 🔥 data-URI favicons on `privacy.html`, `terms.html`, `status.html`, `commands.html` with the hexagon/ember brand SVG (`brand/ashenai-icon-512.svg`).
- Replaced the 9 emoji `<h2>` headers in `commands.html` (🔑💬🎭🎲⚔️📊🛡️❓) with plain-text equivalents.
- Dashboard pages now use the brand SVG icon in the sidebar logo and status indicator dots instead of emoji.

## Known gaps, tracked rather than hidden:

- The Bifrost bot-side integration is optional; its separate host, persistent volume, admin account and virtual key must be provisioned and tested before enabling `BIFROST_URL`.
- Image generation and text-to-speech are implemented as optional commands. Users can connect their own image/voice credentials in `/setup`; the operator can configure shared Cloudflare image and Deepgram voice defaults. Live provider generation still requires a production smoke test, and provider free quotas/prices can change. Video generation is intentionally out of scope.
- The Docker image is immutable and starts `python main.py` directly. Rebuild and redeploy the image to update code; mount `/data` persistently for SQLite.
- Hosting/domain for og:image absolutization, `#welcome`/#`faq` lines, legal second-person review remain with the user.

# AshenAI

A free Discord AI bot with personal BYOK and an optional capped global OpenRouter free route. One bot, many providers (OpenAI, Anthropic, Google, Groq, DeepSeek, Mistral and more). Personal provider requests use the requesting user's own API key; the optional global free route uses the operator's OpenRouter key and shared limits.

**Stack:** Python (discord.py) + SQLite + optional [Bifrost](https://docs.getbifrost.ai) gateway · Runs on Termux, Docker or any VPS.

## What it does

**Chat**

- **`/setup`** — private key window: pick a provider, paste your key and model. The key is tested before it is saved, then stored encrypted (AES-256-GCM).
- **`/chat`, `/ask`, @mention, reply, DMs** — streaming replies that grow live, remembered per channel, split cleanly across messages (code blocks stay intact).
- **Buttons** — Regenerate, Shorter, Continue, Delete under every answer.
- **`/compare`** — ask two models the same question side by side.

**People and servers**

- **Characters** — `/character create`, `/character say`, plus `/character publish` and `/character install` to share a character by code.
- **`/lore` `/channelpersona` `/allowhere` `/autothread` `/serversetup`** — server context and channel configuration.
- **`/catchup`** — summarize recent channel messages with a confirmation step.

**Study, games and fun**

- **`/quiz` `/trivia` `/arena` `/leaderboard` `/toolbox` `/qotd`** — quizzes, games and utilities.
- **`ash <action> [@target / text]`** — reaction GIFs from `nekos.best`.

**Code help** — `/explain-error`, `/review`, `/regex`, `/sql`.

**Usage and privacy**

- **`/usage` `/insights` `/ownerstats` `/budget` `/retention`** — usage limits and counts.
- **`/privacy` `/revoke` `/deletedata` `/export` `/keyguard`** — privacy controls.

## Quick start

```bash
git clone https://github.com/resheeruu/AshenAI.git
cd AshenAI
pip install -r requirements.txt
cp .env.example .env
python scripts/gen_master_key.py
# Set MASTER_KEY and DISCORD_TOKEN in .env
python -m unittest discover -s tests -v
python main.py
```

You need a Discord bot application with Message Content Intent enabled.

### Bifrost or direct mode?

| | Bifrost mode | Direct mode |
|---|---|---|
| Setting | `BIFROST_URL=https://your-private-bifrost-host` plus `BIFROST_VIRTUAL_KEY` | `BIFROST_URL=` (empty) |
| Provider credentials | Per-request caller key via direct-key passthrough | Per-request caller key |
| Processes | Bot + separately hosted Bifrost | Bot only |

Bifrost is optional. If enabled, use the hardened `bifrost/config.json`, require a dedicated virtual key, disable content logging, protect the dashboard, and keep its data directory persistent. See [Bifrost deployment and verification](docs/bifrost.md). Do not put users' provider keys into Bifrost's shared provider-key pool.

## Folder layout

```
ashenai/
├── main.py
├── requirements.txt
├── .env.example
├── Dockerfile
├── bifrost/config.json     hardened Bifrost configuration
├── bot/
├── core/
├── scripts/
├── tests/
├── website/
└── data/                   persistent SQLite database (never commit)
```

## Security rules

- `.env` is gitignored and docker-ignored. Never commit it or bake it into an image.
- `MASTER_KEY` encrypts each user's saved provider key. Back it up separately from database backups.
- The database stores encrypted provider credentials; keys are decrypted in memory for requests.
- Personal BYOK requests must use only the requesting user's credential. The optional global OpenRouter key is a separate capped fallback route for users who have no personal credential; it is never silently substituted after a personal key fails.
- Never log raw provider keys, Bifrost virtual keys, or prompt/response content in the gateway.

## Continuous integration and deployment

GitHub Actions runs Python and TypeScript tests, builds/pushes the Docker image, and deploys the OAuth Worker when `main` changes. The Bifrost gateway is a separate service and is not provisioned by those workflows.

## Bifrost status

The repository contains the bot-side integration and a hardened Bifrost configuration template. The actual Bifrost service, persistent volume, dashboard admin account, virtual key, and bot-host environment variables must be provisioned in the hosting platform and verified there before the gateway can be called production-ready.

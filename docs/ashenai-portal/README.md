# AshenAI System Portal

This folder contains a self-contained, responsive HTML documentation portal plus detailed Markdown references. Open `index.html` locally or publish this folder through the existing repository's documentation mechanism. The production public website and dashboard source are consolidated in the sibling `website/` directory.

## Contents

- `index.html` — interactive documentation homepage and visual architecture overview.
- `assets/site.css`, `assets/site.js` — local styling and navigation behavior; no build step or external JS dependency.
- `docs/architecture.md` — component map, request lifecycles and data flows.
- `docs/discord.md` — Discord application, intents, command domains, permissions and user workflows.
- `docs/hosting-wispbyte.md` — single-host topology, public routes, configuration names, persistence and deployment.
- `docs/security-flood.md` — threat model, flood/abuse scenarios, implemented limits, gaps and incident response.
- `docs/operations.md` — monitoring, release, backup, restore and troubleshooting procedures.

## Scope and accuracy

This handbook is based on the AshenAI repository and the production architecture decisions documented for it. It distinguishes code-observed limits from infrastructure protections that need host confirmation. Provider quotas, model availability and pricing change. Never treat this handbook as a substitute for checking current provider documentation or live server settings.

## Security

No secret values, tokens, OAuth client secrets, provider API keys, encryption master keys, account identifiers, or internal host addresses belong in this folder. Environment variable names are documented; values must remain in the Wispbyte environment manager or an approved secret store.

## System constraints

- Wispbyte is the sole production host.
- The web app, dashboard/API, OAuth callbacks and Discord bot share one AshenAI application process in single-host mode.
- The native in-process AshenAI gateway is the AI routing layer; do not reintroduce Bifrost.
- `website/` in the bot repository is an offline fallback; `AshenAI-Project/AshenAI` is the canonical repository; `website/` contains the consolidated public website and dashboard source.
- SQLite data is persistent and must not be deleted or relocated during ordinary releases.
- Image generation and one Great Sage TTS identity are in scope; video generation is intentionally out of scope.

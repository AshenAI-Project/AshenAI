# Implementation Plan: AshenAI v2 source documents → live bot

## Source materials

This plan was informed by the AshenAI v2 build guide, public launch plan, website visual guide, and private project notes. Those source documents are not stored in this repository; local device paths are intentionally omitted.

## Current repository baseline

- Repository: `resheeruu/AshenAI`.
- Runtime: Python Discord bot with SQLite persistence.
- Optional infrastructure: Cloudflare Worker OAuth gateway and Bifrost integration.
- Website: static HTML/CSS under `website/`.
- Tests: Python unittest suite and Vitest/TypeScript Worker suite.
- This checklist is a planning record, not proof that a feature is live or production-ready. Current status must be established from source, CI, and deployment verification.

## Architecture decisions

- **Brand wins**: documented ember-orange forge theme (`#121212`, `#1E1E22`, `#E9ECEF`, `#E8590C`, dark text on orange) replaces the violet callback page. No emoji in v2 — inline SVG hexagon/flame instead.
- **Starter stays OFF**: port `core/starter.py` + `core/routing.py` from `ashenai (1).zip` but keep `STARTER_ENABLED=0`; the Launch Plan puts backend choice behind an owner decision (pooled free-tier keys likely violate provider terms).
- **Vertical slices**: each task leaves tests green and the bot deployable; Production deployment is separate from CI and requires explicit verification of the configured host and credentials.

## Task list (details in `tasks/todo.md`)

### Phase 1: Brand + UI (first, per owner)

- [ ] Task 1: Ember theme + no-emoji callback page in `worker_gateway.ts`; update TS tests.

### Checkpoint: Phase 1

- [ ] Python 140/140, helper checks, commit + push, live HTML check.

### Phase 2: Starter allowance (disabled)

- [ ] Task 2: Port starter/routing modules + config flags, tests, default OFF.
- [ ] Task 3: Wire optional starter route into `/chat` behind kill switch.

### Checkpoint: Phase 2

- [ ] Tests pass, starter disabled by default, no public free-tier exposure.

### Phase 3: Group A quick wins

- [ ] Tasks 4–8: splitter, persistent buttons, model autocomplete, try-another-model, export chat, feedback/status, stop button.

### Checkpoint: Phase 3

- [ ] Tests pass after every 2 tasks; Wispbyte bot online.

### Phase 4: Website/legal (later)

- [ ] Task 9: Integrate 45.8 KB landing page + brand pack into repo `website/`.
- [ ] Task 10: Fill legal page placeholders only with owner approval.

## Risks and mitigations

| Risk                                   | Impact | Mitigation                                             |
| -------------------------------------- | ------ | ------------------------------------------------------ |
| Starter backend legal terms            | High   | Keep disabled; no pooled keys until owner decides      |
| Brand change breaks current UX tests   | Medium | Update tests with the HTML, verify live page           |
| Large feature library destabilizes bot | Medium | One vertical slice per commit, run 140 tests each time |

## Open questions

- Exact starter backend (owner decision; currently left OFF).
- Whether to replace the repo `website/` with the 45.8 KB landing page verbatim.

_Tasks tracked in `tasks/todo.md` (default checklist target)._


## Phase 5: Media capabilities — pending

The current repository inventory does not show an image-generation or text-to-speech implementation. Treat these as missing product features, not completed capabilities.

- Image generation only; do not add video generation.
- Add TTS with one consistent male Great Sage-inspired voice rather than a rotating voice catalog.
- Research current free/low-cost providers and their licensing, rate limits, data handling, and uptime before selecting an API.
- Implement provider adapters behind explicit configuration and usage limits; preserve BYOK and avoid making a paid provider mandatory.
- Add tests for provider errors, timeouts, content validation, and Discord attachment limits.
- Keep generated media optional and ensure the core text-chat bot still works if media providers are unavailable.

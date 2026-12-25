# AshenAI end-to-end implementation roadmap

**Updated:** 25 December 2026  
**Repository:** `resheeruu/AshenAI`  
**Production:** Wispbyte single-host deployment only  
**Audit base main:** `e2d881637c02d3c35e5c14257ac7ea5d26b7dd56`

This is the current architecture and delivery roadmap. For the only active task list, see [`tasks/plan.md`](../tasks/plan.md). Dated audit reports and engineering changelogs preserve historical snapshots; older test counts and status statements in those reports must not be treated as current.

## Product and architecture boundaries

- AshenAI is a Python `discord.py` bot with SQLite, an authenticated website/dashboard and an in-process AI gateway.
- Provider requests are made through native adapters from the Wispbyte-hosted Python process. The active runtime does not require Bifrost, Render, LocalAI, a sidecar or a second gateway host.
- Discord requests use the caller's personal credentials unless a feature's explicit policy permits a capped operator-global free route. Dashboard Playground and Template Studio use only the signed-in user's saved credentials.
- Provider discovery is informational. Discovery metadata never grants routing or free-tier eligibility by itself; native adapter support and manual billing evidence are required.
- Image generation is in scope. TTS is one fixed masculine Great Sage voice: Deepgram Flux Cliff (`flux-cliff-en`) at speed `0.65`, expressivity `0`, with loudness normalization. Video generation and voice selection are out of scope.
- Wispbyte is the only production host. Website, dashboard API, Discord OAuth and OpenRouter OAuth are served from the same host.

## Current source map

| Area | Source of truth |
|---|---|
| Discord bot and commands | `main.py`, `bot/` |
| Provider routing, credentials and media | `core/gateway.py`, `core/providers/`, `core/credentials.py`, `core/media.py` |
| SQLite, encryption and privacy lifecycle | `core/db.py`, `core/vault.py`, `bot/privacy.py`, `bot/privacy_cog.py` |
| Same-host dashboard and OAuth API | `bot/api.py`, `bot/dashboard_auth.py`, `bot/openrouter_oauth.py`, `bot/provider_api.py`, `bot/template_api.py`, `bot/server_api.py` |
| Website and dashboard frontend | `website/` |
| Local website staging | `core/site_runtime.py` |
| CI and supply-chain checks | `.github/workflows/`, `.github/dependabot.yml` |
| Active engineering checklist | `tasks/plan.md` |

### Retained legacy components

`worker_gateway.ts`, `wrangler.toml`, `.github/workflows/deploy-worker.yml`, `gateway_oauth.py` and `migrations/20261207_oauth_credentials.sql` describe an older Cloudflare OAuth Worker path. They are not part of the active Wispbyte runtime. Earlier read-only audits confirmed deployed legacy Workers and D1/KV bindings still exist, so these files must not be deleted until callback traffic, external consumers, stored credentials and migration/revocation paths are reviewed and explicitly retired.

`website/ashenai-assets.zip` is not an obsolete website export: Docker, CI and `main.py` use it to extract Discord emoji assets. The redundant website bundle ZIP exports are removed by PR #67. The same PR corrected `.dockerignore`: the real website source is now included in the Docker context while prototypes/docs and non-runtime archives stay excluded; the Docker build asserts the required public pages exist.

## Delivery status

- PRs #58–#64 and #67–#68 are merged. PR #67 consolidated stale planning docs, excluded prototype/reference content from public website staging, and corrected the Docker build context so the single-host image includes its required website source. They cover Usage Insights accessibility/analytics, My Servers rendering, the QOTD channel selector, static image accessibility, Great Sage pacing/loudness, roadmap reconciliation and the real seven-day bot-request metric.
- PR #64 exact-head validation passed 724 Python tests, TypeScript typecheck/tests, Docker build and CodeQL.
- PR #67 exact-head Tests and Docker image build passed; the subsequent `main` push repeated both successfully. CodeQL on the latest push was still running at the last check.
- Wispbyte read-only deployment history last showed the latest main SHA queued. Source merge is not proof of production deployment.
- No live media, authenticated dashboard, OAuth mutation, restart-persistence or backup/restore acceptance is claimed from offline CI.

## Priority order

1. Confirm the exact deployed Wispbyte SHA and successful deployment state through read-only deployment metadata.
2. Complete owner-controlled Discord media smoke tests: verify the actual `/imagine` image attachment and listen to `/speak` audio.
3. Complete authenticated Discord OAuth and dashboard account-isolation, CSRF, provider-key, Playground, Template Studio, Marketplace, My Servers and server-settings journeys.
4. Verify restart persistence and backup/restore using an isolated database copy only.
5. Review pre-existing CodeQL findings and obtain an independent security scan when access is restored.
6. Review provider-intelligence snapshots and billing evidence before any provider is made routable.
7. Retire the old Cloudflare Worker/D1/KV path only after callback and data migration evidence, explicit owner approval and a verified Wispbyte-only flow.
8. Prune merged/superseded Git branches after verifying merge state; do not discard the six unmerged snapshots/fix branches without reviewing their unique commits.
9. Complete owner legal review of privacy/terms placeholders and final product claims.

## Branch review and consistency

- Guide-route and writable-site-runtime branches are superseded by current source.
- The media-reset branch is superseded by current media-reset implementation and regression tests.
- Provider-intelligence snapshots are informational only; they do not grant billing or routing approval.
- Do not force-merge stale branches. Branch deletion requires a separate cleanup action.

## Release and safety policy

- The user has authorized squash-merging PRs once exact-head tests, security analysis, build checks and review are clean.
- Merging to `main` triggers Wispbyte's configured automatic pull/deploy/restart. Do not separately invoke manual deploy or restart without explicit approval.
- Never change production DB location/data or `MASTER_KEY`; never expose tokens, provider keys, OAuth credentials or Wispbyte console output.
- Do not deploy to Vercel, Cloudflare Pages/Workers, Render or any other host.
- Keep offline test results, source-level checks, public website checks and live authenticated/provider acceptance clearly distinguished.

## Active focused phase — Discord interaction reliability (25 December 2026)

**Branch:** `fix/discord-rating-interaction-ack`  
**Base main:** `e2d881637c02d3c35e5c14257ac7ea5d26b7dd56`

- [x] Defer Good/Bad reply-rating component interactions before SQLite work.
- [x] Send rating success, missing-metadata and database-failure results through safe ephemeral follow-ups.
- [x] Add regression tests proving acknowledgement precedes rating persistence for both rating controls.
- [x] Document the callback acknowledgement contract in the Components V2 guide.
- [ ] Run full Python tests, TypeScript checks, dashboard syntax checks, website validation and Docker build on the exact PR head.
- [ ] Review callback behavior in an isolated Discord test guild, including persistent buttons after restart.
- [ ] Add a shared error boundary for the remaining persistent controls in a separate follow-up phase after the rating fix is validated.

This phase addresses a concrete acknowledgement gap; it does not prove the exact historical 3:08 AM interaction failure was caused by a Good/Bad click. Do not claim the incident is fully explained until an isolated reproduction or privacy-safe callback trace confirms the action.

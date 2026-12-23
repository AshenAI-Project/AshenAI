# AshenAI end-to-end implementation roadmap

**Updated:** 23 December 2026  
**Repository:** `resheeruu/AshenAI`  
**Production:** Wispbyte single-host deployment only  
**Current main:** `e2d881637c02d3c35e5c14257ac7ea5d26b7dd56`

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

- No blanket release authorization is in effect. Every merge to `main` is a production release action because it triggers Wispbyte auto-pull/restart; obtain explicit approval for each release.
- Merging to `main` triggers Wispbyte's configured automatic pull/deploy/restart. Do not separately invoke manual deploy or restart without explicit approval.
- Never change production DB location/data or `MASTER_KEY`; never expose tokens, provider keys, OAuth credentials or Wispbyte console output.
- Do not deploy to Vercel, Cloudflare Pages/Workers, Render or any other host.
- Keep offline test results, source-level checks, public website checks and live authenticated/provider acceptance clearly distinguished.

## Current engineering checkpoint — 23 December 2026

This section supersedes older delivery-status, branch, test-count and deployment statements above where they conflict. The live baseline was re-read from GitHub: main is `e2d881637c02d3c35e5c14257ac7ea5d26b7dd56`; the complete recursive Git tree contains 522 entries and is not truncated. The latest main commit (21 December 2026) reverts an unreviewed backup/restore guide from main. The backup implementation and runbook remain in draft PR #85 and are not part of main.

### Open pull requests and exact-head CI

All nine open PRs were fetched individually. Tests, Docker build and CodeQL are completed successfully on the exact heads below as checked on 23 December 2026:

| PR | Exact head | Current review position |
|---|---|---|
| #85 | `0b9b39a0e33b1fa929d1bd1c2ff26518b961841c` | Backup/restore and staging safety; CI passed; Wispbyte volume behavior still needs isolated acceptance. |
| #84 | `b0dff66a6c2c58191ed74dacc881b31822ca7f2d` | Manual moderation foundation; privacy/retention and live role-hierarchy acceptance remain. |
| #83 | `257bb9cea4b583df69fae550ba5262a81055c0ed` | Provider-logo fallback; supersedes #79. |
| #82 | `debe68034ef2ee744ab1e1357d14e4b0ed1acd46` | Dashboard authorization and template recovery; live OAuth acceptance remains. |
| #81 | `1e6c69b158fb87a40a8abaac19456bc1490c9f9e` | Native gateway without Bifrost; provider/media acceptance remains. |
| #80 | `e811bf696647d27e3cdd6555b178d9ed89760558` | Superseded by #81; do not merge independently. |
| #79 | `4573946ac19adecd3aa4a84644d809833c4656ad` | Superseded by #83; do not merge independently. |
| #78 | `2a5338583c8a14fe593f11b932d9ed91c227f196` | Legal readiness draft; operator identity, privacy contact, subprocessors, retention, transfer safeguards and asset provenance remain blockers. |
| #76 | `aabbeef7fd7a02668031acad2b190c3e58ab1e9a` | Accessibility/mobile UX; exact-head CI passed. |

CI success is source-level evidence only. It does not prove authenticated Discord OAuth, live provider generation, real audio playback, production persistence or backup recovery. Stacked PRs #82–#85 depend on #81/#84; reconcile base branches and combined diffs before any release. PR #76 and #78 are based on an older main SHA and need integration review against current main.

### Current phase gates

1. **Phase 0 — baseline and documentation:** synchronize all roadmap/checklist SHA and PR status claims (this change); keep historical audit snapshots clearly historical.
2. **Phase 1 — native provider gateway:** review #81 and its complete diff; validate Free/Paid separation, encrypted BYOK lifecycle, provider adapter safety, and fixed Deepgram Flux Cliff Great Sage behavior.
3. **Phase 2 — dashboard and templates:** review #82 against #81; prove per-request guild authorization, CSRF, rollback safety and no cross-account inference.
4. **Phase 3 — provider UX:** review #83 on #81; retain safe logo fallback and accessible labels.
5. **Phase 4 — Discord moderation:** review #84; define retention/deletion/export treatment for case records and complete owner-controlled permission/role-hierarchy acceptance.
6. **Phase 5 — backup/restore:** review #85; validate backup location permissions and Wispbyte volume behavior in isolated staging; never touch production DB during tests.
7. **Phase 6 — public site/legal/accessibility:** reconcile #76 and #78 with current main, verify all public pages, complete owner/legal and asset-provenance review.
8. **Phase 7 — live acceptance:** verify Wispbyte deployed SHA through read-only deployment metadata when available; run owner-controlled OAuth, BYOK, image attachment and Great Sage audio acceptance.

### Current operational limitations

- Public homepage was freshly fetched on 23 December 2026 and returned HTTP 200. It describes BYOK, Free-by-default/Paid-by-choice, and the Discord-only OpenRouter free route; product-tour metrics are explicitly sample data.
- Wispbyte AI pass is inactive in the connected account, so deployment history and server status cannot currently be verified. Do not infer production SHA from GitHub main.
- `.github/workflows/deploy-worker.yml` remains `workflow_dispatch` only. Do not invoke it; legacy Worker/D1/KV retirement requires separate evidence and approval.
- Docker PR workflow does not push images on `pull_request`; publishing is limited to non-PR events. A merge to main still triggers Wispbyte's configured release path.
- No production action, database access, migration, restart, deployment or secret change was performed during this checkpoint.

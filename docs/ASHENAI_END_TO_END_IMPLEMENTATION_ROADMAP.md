# AshenAI — end-to-end implementation roadmap

**Updated:** 1 January 2027  
**Canonical repository:** AshenAI-Project/AshenAI (the supplied `resheeruu/AshenAI` URL redirects here)  
**Production host:** Wispbyte single-host deployment only  
**Latest verified `main` commit:** `f2517b55a8afc7b90f36869416c8ba87eb7de3d4` (27 December 2026). Main Tests, Docker build and CodeQL runs completed successfully on this exact SHA on 29 December 2026.  
**Production verification:** the public homepage, `/healthz`, `/readyz` and `/api/v1/commands` returned HTTP 200 on 30 December 2026. The live command catalog reports 83 flattened actions and does not include standalone `/reset` or `/compare`. Wispbyte AI Pass is inactive, so deployment history and live commit cannot be verified; do not claim that current `main` is deployed.

The authoritative checklist is [tasks/plan.md](../tasks/plan.md). This roadmap summarizes the current architecture, verified releases and the remaining release gates. Older dated audits are historical snapshots and must not be treated as current status.

## Current architecture

- One Wispbyte Python process runs the Discord bot, public website, dashboard API and OAuth callbacks.
- The AI control plane is AshenAI's native in-process gateway with native provider adapters.
- Bifrost, Render gateway, LocalAI/local models, a separate API host and a required Cloudflare relay are not part of the active runtime.
- Discord personal inference uses the caller's authorized credentials. The operator's shared OpenRouter route is Discord-only.
- Dashboard Playground and Template Studio use only the signed-in user's saved credentials.
- Provider discovery informs the catalog but does not prove a model is free, available or eligible for automatic routing.
- Paid/unknown automatic failover remains off by default and requires explicit user opt-in and exact provider/model consent.
- Image generation and one fixed Great Sage TTS identity are in scope. Video generation and local model runtimes are out of scope.

## Latest engineering releases

| PR | Merged change | Result |
|---|---|---|
| #156 | Paid auto-failover consent, exact model consent and token-budget/output-cap safeguards | Merged; tests, Docker and CodeQL passed |
| #157 | Atomic personal daily request and daily/monthly token reservations for Discord chat, character replies and /compare | Merged; tests, Docker and CodeQL passed |
| #158 | Per-user serialization of dashboard usage checks, inference and usage persistence for the single-process Wispbyte runtime | Merged; tests, Docker and CodeQL passed |
| #159 | Forward output-token caps through Anthropic and dashboard inference; estimate missing successful dashboard token usage | Merged; tests, Docker and CodeQL passed |
| #160 | Dashboard privacy center with accurate Discord privacy-control descriptions | Merged; tests, Docker and CodeQL passed |
| #161 | Usage Insights distinguishes provider-reported and estimated usage | Merged; tests, Docker and CodeQL passed |
| #162 | Responsive seven-column Usage Insights table | Merged; tests, Docker and CodeQL passed |
| #163 | Remove stale Bifrost Docker ignore and test-fixture references | Merged; tests, Docker and CodeQL passed on PR head |
| #164 | Refresh the current roadmap, historical review labels and Wispbyte recovery guidance | Merged; main tests, Docker and CodeQL passed |
| #166 | Remove retired global `/aimode` instructions from the Gemini guide and align consent copy/tests | Merged; exact-head tests, Docker and CodeQL passed |

PR #173 head `a31bfab` passed Python/TypeScript analysis, unit tests, TypeScript tests and Docker build, then merged as `c9978e7`. Subsequent UX releases #179, #180, #182, #183, #184, #185 and #186 were merged. PR #187 added private Great Sage speed controls, optional Imagine art direction and chat prompt assembly fixes; exact-head checks passed and it merged as `be0c593`. PR #188 refreshed delivery documentation and merged as `acc13b6`. PR #190 hardened Great Sage preference-store failure handling; exact-head Tests, Docker build and CodeQL passed, and it merged as `aaaf245`. PR #192 unified provider/media management under `/settings panel`, reused saved credentials for model changes, and deployed as `162e10c`. PR #193 removed the duplicate `/trivia` alias in favor of `/quiz` and merged as `12007eb` after passing CI. PR #194 moved guided server setup into `/server`, retired `/serversetup`, expanded production-cog wiring tests and refreshed help/website/docs; exact-head checks passed before merge `ee34234`. PR #195 refreshed the authoritative roadmap, command-count and credential lifecycle documentation and dashboard privacy copy; exact-head CI passed before merge `588223e`. PR #196 consolidated notes and reminders into `/memory`, preserved the reminder scheduler, added daily note-expiry cleanup and removed four standalone commands; exact-head checks passed before merge `713a7c2`. PR #197 grouped moderation under `/mod` and preserved authorization/audit behavior; exact-head checks passed before merge `b4dcce7`. PR #198 grouped server configuration under `/server`, nested lore/persona/QOTD and retained guided setup; exact-head checks passed before merge `8b05a80`. PR #199 grouped provider, key, model, consent, budget, retention, personality, profiles, reply style, language, starter and mode actions under `/settings`, with the private hub at `/settings panel`; exact-head Python/unit tests, TypeScript tests, Docker build and CodeQL passed before merge `723373e`. PR #201 synchronized the README, portal and public command reference with the actual nested command paths and latest verified production snapshot; all required checks and CodeQL passed before merge `7bdf7c0`.

## Production status

Public production now reflects PR #199 (`723373e`): `/healthz` is `ok`, `/readyz` is `ready`, and the live command API reports 84 flattened actions across 8 categories with 38 top-level application-command entries (36 slash roots plus 2 context menus). These counts are different counting layers. The current verified runtime snapshot is:
- Single-host website/dashboard API startup.
- Discord connected as AshenAI#1467.
- After PR #199, the live flattened command API reports 84 application actions, including nested subcommands and two message context-menu actions; the 38 unique first-segment names represent 36 slash roots plus 2 context menus. PR #203 is expected to reduce this to 35 slash roots plus 2 context menus while retaining 84 actions.
- 114 application emojis available.

After deployment a60b05dc (3142051), the homepage rendered, /healthz returned status=ok, /readyz returned status=ready, and both reported bot_ready=true and gateway_ready=true. The Gemini guide also passed a live public check: no /aimode command remains and the per-model billing-consent instructions are present. Service health is not proof that a provider inference or authenticated OAuth journey has succeeded.

## Remaining delivery phases

Command-count convention: the startup log counts top-level global slash-command entries; the live registry flattens nested subcommands and includes message context-menu actions. The pre-consolidation baseline was 76 top-level entries and 89 flattened actions. After PR #199, the confirmed deployed catalog reports 38 top-level application-command entries (36 slash roots plus 2 context menus) and 84 flattened actions. PR #203 is expected to reduce the top-level entries to 37 (35 slash roots plus 2 context menus). The command-consolidation design target remains approximately 35 top-level entries, with existing functionality retained as nested actions.

### 1. Live provider and model acceptance
- Test one user-owned provider key and one shared Discord route without exposing credentials.
- Verify Free / Conditional Free / Paid / Unverified classifications against account-specific billing.
- Test provider/model exhaustion, fallback suggestions, retries, quota handling and paid-model consent.
- Verify every native adapter forwards and honors the configured output-token cap.
- Confirm text estimates and token caps are described as estimates/safeguards, not currency-denominated billing limits.

### 2. Image generation and Great Sage TTS
- Run live image generation against each configured provider, including invalid credentials and quota exhaustion.
- Verify image payload decoding, size/type checks and Discord attachment delivery.
- Run live Great Sage voice generation with the configured Deepgram Flux Cliff identity at default speed 1.00x with per-user /settings voice controls.
- Have the owner listen for intelligibility, pacing and voice identity before changing the fixed voice.
- Verify the 10 image + 10 voice shared daily per-user UTC limits, aggregate safety ceilings and personal-key quota isolation.

### 3. Discord command and interaction acceptance
- Exercise all 36 top-level slash-command roots, 2 message context menus and 84 flattened application-command actions after PR #199, then verify the PR #203 reduction to 35 slash roots after its deployment, including nested subcommands in an owner-controlled test guild.
- Verify permissions, ephemeral responses, mobile layouts, interaction timeouts and rate limits.
- Confirm Regenerate/Shorter replace the existing response, Stop halts generation and Thinking indicators clear on all outcomes.
- Verify all 78 Ash actions and their GIF display behavior.

### 4. Dashboard and OAuth acceptance
- Complete real Discord OAuth login/callback/logout and two-account isolation.
- Test provider credential management, Free/Paid consent, Playground, Usage Insights, Template Studio, Marketplace and My Servers.
- Test CSRF, origin checks, cookie flags, session revocation and authorization on every mutation.
- Verify the privacy center's statements against actual command behavior.

### 5. Security, automation and operations
- Configure an ACTIVE main branch ruleset requiring PRs and passing unit-tests, typescript-tests, build-and-push and CodeQL checks; block force-pushes and deletion.
- Verify CodeRabbit, SonarQube Cloud, GitGuardian, Snyk, Imgbot and All Contributors are actually enabled and scanning. Configuration files are not operational evidence.
- CodeRabbit auto-review is disabled for this repository because it has fewer than 10 stars; manual reviews are subject to its free review limit. CodeRabbit Verify also needs a billing-admin update.
- Main-branch unit tests, TypeScript tests, Docker build and CodeQL passed for merge `162e10c`.
- Confirm Wispbyte's current off-node snapshot, download a protected copy, choose encrypted off-host backup storage and perform backup/restore drills on isolated copies only.
- Preserve the exact existing MASTER_KEY separately. Never rotate it or restore over production as part of ordinary deployment.

### 6. Legal, privacy and licensing
- Complete qualified Philippines legal review of the Privacy Notice, Terms, controller/contact disclosures, cookies/analytics, age policy, subprocessors, data locations/transfers, retention/deletion and moderation practices.
- Confirm a privacy-request contact channel that respects the owner's anonymity preference while meeting applicable legal obligations.
- Review third-party image, font, icon, emoji, GIF and source-code licenses. Apache-2.0 covers repository code only; it does not clear bundled third-party assets.
- Determine with qualified counsel whether NPC registration/DPO or other obligations apply. This roadmap is not legal advice or certification.

## Safety and release policy

- Merge only reviewed PRs with passing exact-head CI.
- Wispbyte auto-deploys pushes to main; verify the live commit after each release.
- Keep production SQLite and the exact MASTER_KEY safe. Never delete, relocate, replace or restore the live database without a separately reviewed recovery plan and explicit owner approval.
- Do not expose secrets, tokens, database contents, server addresses or internal account identifiers.
- Keep offline tests, GitHub CI, public HTTP health, provider inference, OAuth login and owner-controlled Discord acceptance as separate evidence categories.


## Engineering run — 30 December 2026

- Confirmed current main SHA `f2517b55a8afc7b90f36869416c8ba87eb7de3d4`; recursive tree contains 583 entries and is not truncated. Re-read README, documentation index, system map, roadmap, task checklist, command registry, test wiring and the Tests/Docker/CodeQL workflow definitions.
- Main exact-SHA workflows passed: Tests run `52100106272`, Docker build run `52100106121`, and CodeQL run `52100106197`.
- Open PR inventory contains PR #204 only. Its exact head `965178f5c20b36d55b6cb4791a03f94a6c6e5f34` has successful Tests (`52092015879`), Docker (`52092015872`) and CodeQL (`52092015921`) runs, but its base SHA is stale (`c790d51835992b3e44acecd99ee170c0dbdc6618`). It remains open and is not merged.
- The live public command catalog returns 83 flattened application actions. `/ask` and `/chat` exist, while `/reset` and `/compare` are absent. The source confirms their previous reset and comparison implementations survive only as `/ask` controls. This violates the standing requirement to keep all four as independent roots.
- A focused compatibility PR restores `/reset` and `/compare`, reuses the existing history and comparison logic, and adds command-wiring regression coverage plus README, website and registry documentation. Existing `/ask` controls remain available. `/compare` delegates to `run_compare`, preserving current provider authorization, exact-model consent and token-budget reservation checks.
- Public homepage and health/readiness endpoints returned HTTP 200. Do not interpret health payload internals as evidence of provider inference. Wispbyte AI Pass is inactive; deployment history and deployed SHA remain unverified. No production actions were performed.
- Acceptance gates: exact-head Python/TypeScript tests, Docker build and CodeQL must pass; review command sync/permission behavior; only after explicit release approval may a main merge trigger Wispbyte auto-deploy. Keep fixed Deepgram Flux Cliff voice and no video generation unchanged.


## Engineering run — 31 December 2026

- Fresh GitHub inspection reconfirmed main SHA `f2517b55a8afc7b90f36869416c8ba87eb7de3d4`, signed commit dated 27 December 2026. Recursive tree: 583 entries, not truncated; 7 workflow files. Re-read README, `docs/INDEX.md`, `docs/PROJECT_MAP.md`, this roadmap, `tasks/plan.md`, command registry, tests and CI workflow definitions.
- Main exact-SHA workflows passed: Tests run 52100106272, Docker build run 52100106121, CodeQL run 52100106197. Open PR inventory: #204 and #206. PR #204 head `965178f5c20b36d55b6cb4791a03f94a6c6e5f34` has Tests, Docker and CodeQL successful but retains stale base `c790d51835992b3e44acecd99ee170c0dbdc6618` and is not mergeable; leave open pending owner/review decision.
- Fresh Firecrawl checks on 31 December: homepage, `/healthz`, `/readyz`, and `/api/v1/commands` all returned HTTP 200. The live catalog still reports 83 flattened actions and lacks standalone `/reset` and `/compare`. Do not expose operational details from health payloads or infer deployed SHA from HTTP health.
- PR #206 initially failed its Python suite on exact head `01d90e415baf6790c9362f010e1f6f723f7a8409`: 1,041 tests ran, with one stale negative assertion in `tests/test_help_status.py` requiring `compare_cmd` not to exist. TypeScript tests, Docker build and CodeQL passed on that same head. The failure was a test-contract contradiction, not a command implementation failure.
- Updated that regression test to require both `compare_cmd` and the shared `run_compare` path. New exact head: `319f68cc3b95f64564399d56bb5f6a75adc327a4`. The PR-head workflow query returned no runs at the time of this check; exact-head CI must be rechecked and must pass before this phase is accepted.
- Reviewed PR #206 diff: `/reset` clears only the invoking user's current-channel history and responds privately; `/compare` delegates to `run_compare`, retaining existing provider authorization, exact-model consent and token-budget protections. Existing `/ask` controls remain. No schema or database migration, credential, production setting or deployment change.
- Wispbyte AI Pass remains inactive; deployment history and deployed commit cannot be verified. No console output read; no production action, merge or deployment performed. Keep Deepgram Flux Cliff as the sole Great Sage voice; no video generation.

Acceptance gates: run Python/TypeScript tests, Docker build and CodeQL on exact PR #206 head `319f68cc3b95f64564399d56bb5f6a75adc327a4`; review the resulting diff and command permission/scope semantics; retain draft status until all required checks pass. Release still requires separate explicit owner approval.


## Engineering run — 1 January 2027

- Fresh GitHub inspection: canonical repository `AshenAI-Project/AshenAI`; `main` remains `f2517b55a8afc7b90f36869416c8ba87eb7de3d4` (signed commit dated 27 December 2026). Full recursive tree contains 583 entries, `truncated=false`, with 45 top-level paths and 7 workflow files. Re-read README, `docs/INDEX.md`, `docs/PROJECT_MAP.md`, roadmap, task checklist, command registry and the active Tests, Docker and CodeQL workflow definitions.
- Main exact-SHA workflow runs remain successful: Tests `52100106272`, Docker build `52100106121`, CodeQL `52100106197`.
- Open PR inventory: #206 and #204. PR #206 head `2b92adeeeec6d20dbc606bd0e7ce74fd061c1523` is mergeable and remains draft. Its exact-head Tests run `52872059100` passed both Python unit tests and TypeScript tests; Docker build `52872059090` passed (the Docker Hub login/push step was skipped for the pull request); CodeQL `52872059081` passed. All required jobs completed successfully.
- PR #206 review confirms `/reset` clears only the invoking user's current-channel scope and replies privately. `/compare` delegates to the existing `run_compare` implementation, retaining supported-provider validation, allowed-channel checks, exact-model authorization, personal request limits and a two-request token-budget reservation. Existing `/ask` controls remain. Eight files changed: README, `bot/commands.py`, roadmap, command registry, task checklist, two regression-test files and website command reference. No database schema, credentials, secrets or production settings changed.
- PR #204 head `965178f5c20b36d55b6cb4791a03f94a6c6e5f34` still has successful Tests `52092015879`, Docker `52092015872` and CodeQL `52092015921`, but its base is stale and GitHub reports it not mergeable. Leave it open; do not merge.
- Fresh public Firecrawl checks on 1 January: homepage, `/healthz`, `/readyz` and `/api/v1/commands` returned HTTP 200. The live command registry still reports 83 actions and does not contain standalone `/reset` or `/compare`, confirming that PR #206 is not yet reflected in the live runtime. Do not disclose health-response internals or infer the deployed commit from HTTP health.
- Wispbyte deployment history and deployed commit remain unverified. No console output was read, and no production configuration, database, deployment or restart was changed.

Acceptance gates: retain PR #206 as draft until owner review of Discord command registration/sync and live behavior. Its current exact-head CI is green, but this does not prove deployment or authenticated Discord acceptance. Release still requires separate explicit owner approval. Keep Wispbyte as the only production host, Deepgram Flux Cliff as the sole Great Sage voice, no voice picker, and no video generation.

# AshenAI — end-to-end implementation roadmap

**Updated:** 27 December 2026  
**Canonical repository:** AshenAI-Project/AshenAI  
**Production host:** Wispbyte single-host deployment only  
**Latest `main` commit:** `7bdf7c06c5bc81fb969e5475bd1cedbf94d30d1b` (PR #201, documentation refresh). Latest feature release PR #199 (`723373e`) passed exact-head Python/unit tests, TypeScript tests, Docker build and CodeQL.
**Latest confirmed production:** PR #199 commit `723373e` is reflected by the public command API. `/healthz` returns `ok`, `/readyz` returns `ready`, and `/api/v1/commands` reports 84 flattened actions and 38 top-level application-command entries (36 slash roots plus 2 message context menus).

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



## Engineering run — 2 January 2027

- Fresh GitHub inspection reconfirmed canonical repository redirect to `AshenAI-Project/AshenAI`, main SHA `f2517b55a8afc7b90f36869416c8ba87eb7de3d4`, and full recursive tree of 583 entries (`truncated=false)); 7 workflow files and 100 test files. Re-read README, docs index, system map, this roadmap, task checklist, recent commits and active CI definitions.
- Open PR inventory: #204, #206, #207, #208 and #209. Exact-head Tests, Docker build and CodeQL runs completed successfully for #206 head `cccd9307c7e09926c314383c1487d24978c85046`; #207 head `912b74ef6dbb697896c5593cd784dee00ca769d6`; #208 head `4964814d02597feb013350abfede6f5d3a1995cb`; #209 head `ff38887300f0e2d99c6bef9be7c8c1da4b34fcb1`. PR #204 remains stale-base/non-mergeable despite green checks. No PR was merged.
- PR #206 remains draft and mergeable. It restores standalone `/reset` and `/compare`, retaining `/ask` convenience controls. The current live public command registry still lacks both commands, so this behavior is not deployed. Owner release approval is still required.
- Fresh live Firecrawl checks on 2 January: homepage and health/readiness/command-catalog endpoints returned HTTP 200. The homepage tour still illustrates legacy `/setup` while the current README and registry describe the unified `/settings panel`; public onboarding copy needs a later focused consistency pass. The live command catalog reports 83 application actions and does not include standalone `/reset` or `/compare`.
- Security finding: unauthenticated `/healthz` and `/readyz` were returning detailed gateway provider counters, latency, last status, cooldown counts and tracked-credential totals. This is operational telemetry, not needed for uptime/readiness probes. A focused draft PR #210 removes the gateway snapshot from both public responses, retains service and readiness booleans, adds regression assertions and documents the boundary in `docs/PROJECT_MAP.md`.
- PR #210 initial head: `f1dba62c787b3ede62f44fb0d59f77103c26cc61`. Source diff reviewed. Exact-head Python/TypeScript tests, Docker build and CodeQL runs have not yet appeared; do not accept the fix until all required checks pass on the latest head.
- Wispbyte MCP read-only discovery confirms the AI Pass is inactive. Server status and deployment history are therefore unavailable; do not access console output or infer the deployed SHA. No production action was taken.
- The Cloudflare OAuth Worker workflow remains manual-only. No external host deployment, database/MASTER_KEY change, merge or restart was performed. Great Sage remains fixed to Deepgram Flux Cliff; no voice picker or video generation.

Acceptance gates: verify all three CI workflows on the final PR #210 head; review endpoint behavior and compatibility with Wispbyte health probes; retain PR #210 as draft pending exact-head checks. Keep PR #206 draft pending Discord command-registration/permission acceptance and explicit release approval. Renew Wispbyte AI Pass before attempting read-only deployment verification.
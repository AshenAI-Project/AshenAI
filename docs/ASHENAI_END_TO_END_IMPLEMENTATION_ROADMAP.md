# AshenAI end-to-end implementation roadmap

**Updated:** 26 December 2026 — PR #156 merged; post-merge Tests, Docker build and CodeQL are queued/running at the latest check.  
**Repository:** `AshenAI-Project/AshenAI`  
**Production:** Wispbyte single-host deployment only  
**Current main:** contains PR #156 and subsequent release-checkpoint documentation updates  
**Live deployed commit:** not verified. Wispbyte AI Pass is expired (0 minutes), so live deployment metadata and health cannot currently be read.

This is the current architecture and delivery roadmap. For the active task list and evidence-backed acceptance gates, see [`tasks/plan.md`](../tasks/plan.md). Dated audit reports and engineering changelogs preserve historical snapshots; older test counts and status statements in those reports must not be treated as current.

## Verified repository checkpoint — 26 December 2026

- The canonical repository is `AshenAI-Project/AshenAI`; default branch is `main`.
- PRs through #156 are merged, including PR #156 (`1aea4cb983e4e6db20fe6b5a4163198ea5e92c8c`), which adds paid auto-failover consent and token-budget safeguards. There are currently no open PRs or open issues in the repository.
- PR #127 corrected Cohere's distinct chat and model-catalog base URLs. Its exact-head Tests, Docker and CodeQL checks passed; all three post-merge push workflows passed.
- PR #128 filters Cohere's catalog to endpoint=chat and requests page_size=1000. Exact-head and all post-merge Tests, Docker and CodeQL checks passed.
- PR #129 prevents provider-key failover after streamed output begins and returns a truthful retry message. Exact-head Python/TypeScript, Docker and CodeQL passed; post-merge Tests, Docker and CodeQL also passed.
- Wispbyte remains the sole production host. The last confirmed live SHA is `6b3be48`; the AI Pass has expired again, so deployment metadata for current main `498a9c96` is unavailable. Do not claim the latest main is live until metadata and health checks confirm it.
- After deployment, the public homepage, /healthz, and /readyz returned HTTP 200. Both health endpoints reported bot_ready=true and gateway_ready=true.
- No manual deployment/restart, production settings change, database operation or secret change was performed.
- PR #133 merged the provider model-catalog contract audit. Its 21-provider matrix distinguishes verified catalog endpoints from curated fallbacks; exact-head and post-merge Python/TypeScript, Docker and CodeQL passed.
- PR #136 merged as `e5a9fde2`; exact-head and post-merge Python/TypeScript, Docker and CodeQL checks all passed. It adds Free/Paid enforcement for personal media across Discord/dashboard, updates Z.AI to paid GLM-Image and supplies the required pseudonymous end-user ID.
- PR #137 merged as `3c3f0937`; exact-head and post-merge Tests, Docker and CodeQL passed. It refreshes the active roadmap and records Wispbyte's expired AI Pass blocker.
- PR #138 merged as `498a9c96`; account-tier-dependent Groq, Gemini and SambaNova free plans are removed from the personal Free allow-list until billing tier can be verified. Only OpenRouter's explicit free routes remain in personal Free mode.
- PR #122 remains a documentation/readiness baseline only, not legal certification or launch approval. The remaining NPC, data-flow, subprocessors, retention, transfer, rights/breach and qualified-counsel gates remain open.
- The active provider registry contains 21 adapters. PR #130 covers model-catalog URL/auth contracts; the broader chat, streaming, error, capability and billing audit remains incomplete.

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

## Historical PR snapshot — superseded by the verified checkpoint above

This section preserves an earlier audit snapshot for traceability. It is not current status; use the verified checkpoint at the top and `tasks/plan.md`.

- PR #81 merged: native in-process provider gateway, Bifrost removed. Release SHA `eda9e48700ee4911fefd99ea75f3622ebde8aa0e`; Wispbyte deployment succeeded.
- PR #88 merged: Good/Bad reply-rating callbacks now acknowledge before SQLite work. Release SHA `34b685919999c787b7847578d06f35efaa7a006f`; Wispbyte deployment succeeded.
- PR #90 merged: manual moderation commands and guild-scoped case history, finite 90-day default retention (configurable 1–3,650 days), privacy export masking, deletion anonymization and updated Privacy Notice. Release SHA `67bd2c12914904a449a8ae9768d812507afebdee`; Wispbyte deployment succeeded and the public Privacy Notice was checked live.
- PR #91 is the current Template Studio guild authorization/partial-install recovery follow-up. Exact head `3e9f204081a039cce36f27b252777ba3da6c9811`, based on current main `67bd2c12914904a449a8ae9768d812507afebdee`. The implementation commit passed exact-head Python, TypeScript/dashboard syntax, CodeQL and Docker checks; the latest documentation-refresh commit is undergoing a fresh exact-head run. Manual owner-controlled test-guild acceptance remains pending.
- PR #83 provider-logo fallback, PR #76 website accessibility/mobile improvements and PR #77 provider-intelligence workflow fallback remain open on older bases and require clean rebases/review.
- PR #78 legal readiness remains draft: Apache-2.0 is proposed, but operator legal identity, privacy contact, verified subprocessors, retention schedule and jurisdiction-specific signoff remain unresolved.
- PR #85 backup/restore tooling remains stacked on the older moderation branch. Review found a concrete stale SQLite sidecar overwrite/symlink edge case; isolated fix commit `a6e57d7094b5d55c6695156e41bf71ce9b331717` is prepared but not yet rebased or PR-reviewed.
- PRs #74 and #75 are stale roadmap/provider-intelligence snapshots and must not be merged without refresh. PRs #79, #80, #82, #84, #86, #87 and #89 were closed as superseded; no duplicate changes were merged.
- Current main `8cf549e959948958018f833da0b12609ba3de3a8` is undergoing exact-main CI and Wispbyte automatic deployment; previous main `537b045` was deployed successfully.
- Wispbyte is the only production host. Cloudflare Workers preview checks are not production deployments; the OAuth Worker workflow remains manual-only. No Vercel, Cloudflare Pages/Workers, Render or other host is a production target.

## Implementation phases

1. **Provider foundation:** PR #81 is released; reconcile PR #83's shared provider-logo fallback and refresh provider-intelligence metadata before changing routing.
2. **Dashboard/server security:** PR #91 adds current guild/Manage Server, CSRF and bot-membership regression coverage; live guild acceptance remains.
3. **Template reliability:** PR #91 hardens partial-failure recovery and rollback snapshots; complete live preview/apply/rollback acceptance.
4. **Provider integrity:** review service-scoped capabilities, credential lifecycle, Free/Paid boundaries, quota evidence, retry/failover and personal-key isolation.
5. **Discord quality:** manual moderation and interaction fixes are released; continue command registration, setup, permission and real media acceptance.
6. **Website/dashboard polish:** rebase PR #76 accessibility and PR #83 provider logos; continue Marketplace, Studio, My Servers and server settings.
7. **Operations/release:** rebase/fix PR #85 backup/restore, verify restart persistence, observability, supply chain and legal signoff.

Live production checks remain owner-controlled and are not substituted by offline CI. The production host remains Wispbyte only; do not deploy to Vercel, Cloudflare Pages/Workers or another host.

## Historical delivery snapshot — superseded by the verified checkpoint above

- PR #81 released: native provider gateway, Bifrost removed; Wispbyte deployment succeeded at `eda9e487`.
- PR #88 released: reply-rating callbacks acknowledge before SQLite work; Wispbyte deployment succeeded at `34b6859`.
- PR #90 released: manual moderation, 90-day default case retention, privacy export masking and deletion anonymization; Wispbyte deployment succeeded at `67bd2c1`. The public Privacy Notice was verified live.
- PR #91 is open for Template Studio guild authorization and partial-install recovery. The code commit passed exact-head CI; the latest docs refresh commit is queued/running and must pass before merge.
- Current main `67bd2c12914904a449a8ae9768d812507afebdee` passed Python, TypeScript/dashboard syntax, Docker and CodeQL. Wispbyte deployment metadata confirms success and server status is running.
- Historical offline test counts, old branch checks and earlier deployment queues are not current evidence.
- No live owner-controlled Discord guild, OAuth account-isolation, provider media, or restore-drill acceptance is claimed until those journeys are performed.

## Priority order

1. Complete PR #91 exact-head CI for the documentation-refresh commit, then perform owner-controlled Discord guild acceptance for authorization, CSRF, preview/apply, partial failure and rollback.
2. Rebase PR #83 provider-logo fallback and PR #76 accessibility/mobile improvements onto current main; combine their Template Studio page changes and run exact-head CI.
3. Rebase PR #77 workflow fallback and verify scheduled provider-intelligence behavior; refresh stale metadata rather than merging PR #75 as-is.
4. Rebase PR #85 backup/restore tooling with sidecar-safety commit `a6e57d7`; validate only with temporary databases and an isolated site directory.
5. Complete real Discord command, moderation, media attachment/audio and restart-persistence acceptance.
6. Complete authenticated OAuth/dashboard account isolation, key reset/revocation, Marketplace, Template Studio and My Servers journeys.
7. Confirm Wispbyte deployed SHA after each release and complete an isolated backup/restore drill; never touch the production database for a test.
8. Finish legal identity/contact/subprocessor review, Apache-2.0 attribution/third-party asset review and final public policy signoff.
9. Retire legacy Cloudflare Worker/D1/KV only after callback/data migration evidence and explicit owner acceptance.

## Branch review and consistency

- Guide-route and writable-site-runtime branches are superseded by current source.
- The media-reset branch is superseded by current media-reset implementation and regression tests.
- Provider-intelligence snapshots are informational only; they do not grant billing or routing approval.
- Do not force-merge stale branches. Branch deletion requires a separate cleanup action.

## Release and safety policy

- Implementation and review may proceed on PR branches. Do not merge to `main` or trigger a production restart/deploy until the owner explicitly approves that release; a push to `main` triggers Wispbyte auto-deploy.
- Never change production DB location/data or `MASTER_KEY`; never expose tokens, provider keys, OAuth credentials or Wispbyte console output.
- Do not deploy to Vercel, Cloudflare Pages/Workers, Render or any other host.
- Keep offline test results, source-level checks, public website checks and live authenticated/provider acceptance clearly distinguished.

## Active phase — manual moderation, privacy and retention

- [x] Add permission-gated manual moderation commands with guild-scoped case history.
- [x] Add a finite moderation-case retention setting (90-day default, 1–3,650-day operator range) and daily expiry cleanup.
- [x] Include associated moderation cases in personal data exports while masking the other participant's identity.
- [x] Anonymize a deleted user's case identifiers/names and clear case reasons/metadata while preserving a limited guild action record.
- [x] Update the public Privacy Notice and moderation runbook with retention and deletion behavior.
- [x] Exact-head Python, TypeScript/dashboard syntax, CodeQL and Docker checks passed before PR #90 merge.
- [ ] Owner-controlled test-guild acceptance for permission hierarchy, moderation commands and case history.
- [ ] Owner legal review of the configured retention period and Privacy Notice before launch.


## Active phase — dashboard guild authorization and Template Studio recovery

- [x] Rebase dashboard guild authorization and Template Studio recovery onto current main after the provider, reply-rating and moderation releases.
- [x] Add current guild/Manage Server authorization, malformed-ID and bot-membership regression coverage.
- [x] Add CSRF rejection/acceptance tests for guild write endpoints.
- [x] Harden partial template installation when resource deletion and rollback-snapshot persistence both fail.
- [x] Document read-only preview, explicit apply confirmation, least-privilege resource creation and guild-scoped rollback.
- [ ] Run exact-head Python, TypeScript/dashboard syntax, CodeQL and Docker checks.
- [ ] Perform owner-controlled test-guild acceptance for Manage Server changes, bot permissions, rollback and manual-cleanup paths.


## Active phase — dashboard provider branding fallback

- [x] Verify `website/dashboard/providers.html` loads `provider-icons.js` before `providers.js`.
- [x] Reuse the shared local provider icon registry for provider cards and accessible fallback labels.
- [x] Add regression tests for provider mark selection, missing icons and safe text fallback.
- [x] Document local registry usage and avoid untrusted remote image URLs.
- [ ] Exact-head Python, TypeScript/dashboard syntax, CodeQL and Docker checks.
- [ ] Review provider logos/attribution and verify the actual dashboard on mobile.


## Active phase — website accessibility and mobile polish (rebased after PR #92)

- [x] Honor reduced-motion preference for homepage smooth scrolling.
- [x] Improve light-theme accent text contrast while preserving brand button fills.
- [x] Restore visible keyboard focus for dashboard form controls.
- [x] Add status-page main landmark and correct provider-guide heading hierarchy.
- [x] Add accessible names to Template Studio import and rollback controls on top of the PR #91 recovery UI.
- [x] Improve homepage hero and phone mockup sizing at narrow widths.
- [x] Add optional deterministic desktop/mobile screenshot capture tooling.
- [ ] Exact-head Python, TypeScript/dashboard syntax, CodeQL and Docker checks.
- [ ] Review screenshots at desktop/mobile widths, keyboard-only navigation, contrast and reduced-motion behavior.


## Active phase — provider-intelligence automation reliability (rebased after PR #95)

- [x] Handle snapshot PR creation permission failures without failing the scheduled refresh.
- [x] Keep the pushed snapshot branch and emit a manual compare URL in the workflow summary.
- [x] Dispatch exact-branch validation without granting actions:write.
- [x] Preserve manual-only Free eligibility/routability approval.
- [ ] Exact-head Python, TypeScript/dashboard syntax, CodeQL and Docker checks.
- [ ] Verify next scheduled refresh and its review workflow.


## Active phase — SQLite backup/restore and site staging safety (rebased after PR #98)

- [x] Add WAL-aware SQLite online backup with integrity verification and restrictive output permissions.
- [x] Require explicit offline confirmation for restore and create a pre-restore backup when a destination exists.
- [x] Verify restored database integrity and preserve rollback copy on failure.
- [x] Reject source-sidecar symlinks and refuse backup writes when destination WAL/SHM/journal sidecars exist.
- [x] Add regression tests for committed WAL data, permissions, overwrite safety, symlink sidecars, restore rollback and site-staging failure preservation.
- [x] Document protected backup storage and offline restore; do not assume Wispbyte's data mount is a backup destination.
- [ ] Exact-head Python, TypeScript/dashboard syntax, CodeQL and Docker checks.
- [ ] Run a backup/restore drill only against temporary database files and an isolated site directory.
- [ ] Owner selects an encrypted, access-controlled backup destination and retention policy before production backups are enabled.


## Active phase — provider credential storage limits

- [x] Ensure disabled saved credentials remain included in duplicate detection and the five-key per-provider storage cap.
- [x] Keep routing lists limited to enabled credentials by default; management callers can explicitly include disabled entries.
- [x] Add regression tests for duplicate disabled keys and disabled-key capacity accounting.
- [x] Document encrypted storage, priority, disable/remove semantics and reset/revocation.
- [ ] Exact-head Python, TypeScript/dashboard syntax, CodeQL and Docker checks.
- [ ] Validate dashboard and Discord key management UX for disabled credentials and owner-managed shared-key revocation.


## Current verified release snapshot — 25 December 2026

- Main: `d959083d2aa72c42f921bd54a470ed8db7aa9fb9`. Python, TypeScript/dashboard syntax, Docker image build and CodeQL checks passed.
- Wispbyte: deployment metadata shows `d959083` queued; previous successful deployment is `8cf549e`. The server is running, but latest main is not confirmed live.
- Released phases: PR #81 native gateway/Bifrost removal; PR #88 rating acknowledgement; PR #90 moderation/privacy retention; PR #91 Template Studio authorization/recovery; PR #92 provider logos; PR #95 accessibility/mobile; PR #98 provider-intelligence workflow fallback; PR #101 SQLite backup/restore; PR #104 Apache-2.0; PR #105 disabled-key cap.
- Only open PR: #106 legal readiness draft. Exact head `d2a241be46706249abb337120426c653f23d90f2`; all exact-head checks passed. It is intentionally not mergeable until owner legal facts and qualified review are supplied.
- No production database backup/restore, MASTER_KEY change or non-Wispbyte deployment occurred.

## Remaining end-to-end acceptance gates

1. Confirm Wispbyte auto-deploy reaches main SHA `d959083`; verify live homepage, commands, privacy and bot health through read-only metadata/site checks.
2. Perform owner-controlled Discord guild tests for Manage Server, bot permissions, Template Studio preview/apply, partial install, rollback and manual cleanup.
3. Test moderation commands, `/deletedata`, export, retention cleanup and deletion with test accounts.
4. Test image generation and fixed Great Sage voice (Deepgram Flux TTS `flux-cliff-en`) with valid credentials and verify playable audio attachments.
5. Test provider discovery refresh, credential rotation/revocation, disabled-key cap and personal/shared isolation.
6. Complete OAuth/session expiry/account isolation, dashboard Playground, Marketplace, Template Studio and My Servers flows on mobile and desktop.
7. Run keyboard-only, reduced-motion, focus, contrast and narrow-screen visual acceptance.
8. Run backup/restore drill only on temporary databases and isolated website directories; owner must choose protected backup storage/retention before production backups.
9. Complete PR #106 legal gate: verified operator identity/contact/jurisdiction, enabled provider/hosting subprocessors, data locations/transfers, age policy, cookies, marketplace/IP terms and qualified legal review.
10. Resolve all remaining security/dependency findings before claiming product completion.


## Active phase — Great Sage Flux TTS contract coverage

- [x] Verify official Deepgram Flux TTS catalog identifies `flux-cliff-en` as American English, male.
- [x] Verify current adapter uses `/v2/speak`, MP3, speed 0.65, expressivity 0 and volume normalization.
- [x] Add a regression test for the exact endpoint, model, request controls and normalized speech text.
- [x] Document the official source and preserve the no-picker/no-video product boundary.
- [ ] Exact-head Python, TypeScript/dashboard syntax, CodeQL and Docker checks.
- [ ] Live credential-backed Discord playback acceptance remains required.


## Discord response editing — PR #110

- [x] Regenerate and Shorter target the clicked assistant message rather than creating a second public answer.
- [x] Keep the old public answer visible while generation runs in a private ephemeral staging response.
- [x] Preserve the old answer on provider failure or cancellation; publish only after successful generation.
- [x] Map each new public reply to its exact assistant-history row; Regenerate/Shorter use that turn even when newer replies exist.
- [x] Add nullable SQLite `answer_meta.history_id` and `message_ids` migrations; legacy messages are backfilled only when timestamp matching finds exactly one assistant row in the same user/scope.
- [x] Persist complete streamed answer message groups; resolve all known chunks and verify bot authorship before replacement; remove old continuation chunks only after the new response publishes successfully.
- [x] Clean private staging chunks on provider failure, fallback, cancellation and success; retain the previous public group if publishing fails.
- [x] Regenerate without deleting the previous assistant history row before success.
- [x] Keep the Shorter instruction transient and replace only the mapped assistant history row in place.
- [x] Refresh answer metadata and persistent rating controls against the final public message ID.
- [x] Keep Continue as a separate follow-up action.
- [x] Add scoped history and persistent-button regression tests; document behavior in the Components guide.
- [ ] Exact latest-head Python, TypeScript, CodeQL and Docker checks must all pass before merge.
- [ ] Owner-controlled Discord acceptance: regenerate, shorter, failure preservation, long answers, double-click behavior, and old messages after bot restart.
- [ ] Wispbyte deployment verification requires an active Wispbyte AI pass; no non-Wispbyte hosting is permitted.

PR: https://github.com/resheeruu/AshenAI/pull/110


## Current release snapshot — PR #108 on main

- PR #108 merged to main as da9e9bd053972686e50926237f6337b5a11cc2c6; its exact-head Python, TypeScript, CodeQL and Docker checks passed before merge.
- Current main exact-head Python unit tests, TypeScript tests, CodeQL and Docker build are all green.
- The public homepage was fetched live and returned HTTP 200. This confirms page availability only, not bot or provider functionality.
- Wispbyte is the only production host. The read-only Wispbyte connector currently reports its AI pass inactive, so the deployed SHA and deployment history cannot be verified. No console output was read.
- PR #109 is a docs-only snapshot now superseded by this branch's roadmap/checklist reconciliation; close it only after this PR contains the full current-main release record.
- PR #106 remains a draft legal-readiness change on a stale base. It is not mergeable and is blocked on verified operator identity/contact/jurisdiction/subprocessor facts and qualified legal review.
- PR #110 remains draft until its exact latest head passes all CI and receives owner-controlled Discord acceptance.


## Verified release checkpoint — PR #133 and PR #136 (26 December 2026)

- PR #133 is merged as `d0674871b7f67c690b5f7ea8cac36e6dae9d9a9b`; its exact-head and post-merge Python/TypeScript, Docker and CodeQL workflows passed.
- PR #136 remains open. It applies Free/Paid checks to personal media setup and generation in Discord and dashboard, replaces the stale CogView integration with paid GLM-Image, passes a stable pseudonymous Z.AI end-user ID, and safely falls back from old saved model IDs.
- On PR #136 latest exact head `b31a6ab77e3f41630cb42a15ce14bc9e35e2ae1b`, Python/TypeScript tests and Docker build passed; CodeQL is running. Do not merge until CodeQL passes and the head remains unchanged.
- Wispbyte remains the only production host. Current main `d067487` is not yet verified live; last confirmed live SHA remains `6b3be48` due to rate-limited deployment metadata checks.


## Verified checkpoint — PR #136 merged (26 December 2026)

- Current main is `e5a9fde2ccd61dccb7bd66a7c244ef3b2fbc83cf`; PR #136 merged after exact-head Tests, Docker and CodeQL passed.
- Post-merge Tests, Docker image build/publish and CodeQL all completed successfully on the merge commit.
- Personal media billing guards cover Discord setup/generation and dashboard setup test/save. Great Sage remains pinned to Deepgram Flux Cliff; no voice picker or video generation was added.
- Z.AI image generation now uses the official GLM-Image endpoint/model and a stable HMAC-derived pseudonymous end-user ID. Old CogView model selections fall back to the current catalog.
- Open PR search returned zero immediately after merge.
- Wispbyte remains the sole production host, but its AI Pass has expired again. The last confirmed live SHA remains `6b3be48`; current main deployment SHA/health are not verified. No manual restart or deployment was performed.


## Account-tier Free-mode safety — PR #138 (26 December 2026)

- AshenAI cannot infer a provider billing tier from an API key. Groq Developer tier requires a payment method and bills token usage; Gemini API keys inherit project billing status; SambaNova Developer tier applies when a payment method is linked.
- PR #138 keeps Groq, Gemini and SambaNova available in Paid mode only, and restricts personal Free BYOK to OpenRouter's explicit `openrouter/free` and `:free` model routes.
- PR #138 also hardens the free fallback candidate list and adds tests to prove Free-mode chains skip tier-dependent providers rather than silently making paid requests.
- Current main at branch point is `3c3f093734ec4c422077ac8c2dfe5ca867b08bec`; Wispbyte AI Pass is expired and live deployment SHA is unverified.


## Verified account-tier Free-mode checkpoint — PR #138 (26 December 2026)

- Current main is `498a9c961fb20e895156e8e21060b6252db532c4`. PR #138 exact-head Tests, Docker and CodeQL passed; post-merge Tests, Docker image build/publish, CodeQL and provider-intelligence refresh passed.
- Personal Free BYOK now permits only OpenRouter's explicit `openrouter/free` route and `:free` variants. Groq, Gemini and SambaNova remain available in Paid mode only because their free-tier eligibility depends on account/project billing state that AshenAI cannot inspect from an API key.
- The Free fallback candidate builder now excludes a current model unless it is explicitly Free-allow-listed. Free failover skips tier-dependent providers and cannot escalate to Paid.
- Provider policy documentation, provider guides, README, status fact, and active checklist were updated with official billing evidence.
- No open PRs remained immediately after PR #138 merge.
- Wispbyte remains the sole production host, but the AI Pass has expired again. Last confirmed live SHA remains `6b3be48`; current main deployment SHA and health are not verified. No manual deployment/restart was performed.


## Live release checkpoint — 26 December 2026 (PR #143)

- Main: `23826390cd773df93dfeb113828120f27ed9f622`.
- Wispbyte auto-deploy: successful; deployed short SHA `2382639`, with pull, dependency install and restart complete.
- Runtime: server running; 73 slash commands synced; 114 application emojis available.
- New production defect from console evidence: Starter BYOK button passes legacy `content` alongside a Components V2 LayoutView. PR #144 removes the incompatible content argument and supplies the AI provider category card directly.
- Recovery defect: setup modal restoration can fail if the original ephemeral card was deleted. PR #144 adds a follow-up card fallback for Discord NotFound.
- OpenAI test request returned insufficient_quota/credit_balance_exhausted. Do not classify provider inference as accepted until tested with an eligible credential/account and a successful response.
- Branch protection remains a required repository-administration action; the available GitHub connector exposes GET-only ruleset/branch-protection reads and no write operation.
- Provider-backed chat/media, complete OAuth and authenticated dashboard, Discord mobile, backup restore, and legal signoff remain explicit release gates.


## Live release checkpoint — PR #144 (26 December 2026)

- PR #144 merged as `d7a2f2631464519396a8f65f23867e019f65f492`.
- Exact-head Python/TypeScript tests and Docker build passed. CodeQL was still running at the last status read; confirm its final result.
- Wispbyte auto-deploy succeeded for `d7a2f26`; pull, dependency installation and restart steps completed.
- Public homepage and dashboard shell loaded after startup. Both `/healthz` and `/readyz` reported bot and gateway ready after the transient restart window.
- The health snapshot showed `tracked_credentials=0`; provider-backed inference is not verified. The earlier OpenAI 429 was an exhausted-credit response and not a successful route.
- Discord OAuth entry is protected behind sign-in; this inspection did not complete a user-authenticated OAuth callback or session test.
- The CodeRabbit check on PR #144 was skipped because the OSS repository requires manual review. Installed security integrations still need operational validation.
- The main branch remains without an enforced protection rule/ruleset per the latest verified metadata. This connector has no branch-protection write action.


## Release checkpoint — PR #156 merged (26 December 2026)

- PR #156 merged by squash as `1aea4cb983e4e6db20fe6b5a4163198ea5e92c8c`.
- Paid and unverified automatic fallback is off by default; fallback requires exact model consent and a separate per-user opt-in. Conditional-Free fallback requires explicit free-tier attestation or that separate opt-in.
- Per-request output tokens are capped (default 2,048; configurable 128–8,192) and preflight checks account for daily/monthly token budgets in chat and two-model comparisons.
- Missing/partial usage reports receive conservative text estimates, including a higher allowance for Unicode/CJK. Token estimates and caps are not a currency-denominated spend guarantee; provider APIs may not honor token caps.
- Exact-head Tests, Docker build and CodeQL passed before merge. Post-merge push workflows are queued/running at the latest check and must be verified separately.
- Wispbyte AI Pass is expired (0 minutes). No post-merge deployment, restart, live SHA, provider inference, OAuth or dashboard acceptance is claimed.
- Current repository searches show zero open PRs and zero open issues. Remaining work is primarily operational acceptance, security administration, provider credentials, website/OAuth testing, legal signoff and Wispbyte deployment verification.

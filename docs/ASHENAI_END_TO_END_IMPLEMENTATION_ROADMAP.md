# AshenAI end-to-end implementation roadmap

**Status snapshot:** 18 December 2026  
**Canonical repository:** https://github.com/resheeruu/AshenAI  
**Production host:** Wispbyte  
**Architecture:** Python discord.py bot + SQLite + same-process AI gateway + same-host website/dashboard/OAuth, with a separate manual-only legacy OAuth Worker path.

This is the living implementation plan for the whole product. It distinguishes implemented source, automated tests, live acceptance, and production release. A green unit suite is not proof that Discord, OAuth, media providers, or the live host work end to end.

## Product guardrails

- Keep AshenAI as one coherent Discord-first product with a private authenticated dashboard.
- Keep provider credentials user-scoped and encrypted. The dashboard uses the signed-in user's own credentials; it must never borrow the operator's Discord fallback.
- Free mode is the default and must never silently route to a paid model. Paid mode is explicit opt-in. A successful API test proves connectivity, not that a provider account or model is free.
- Provider discovery is informational. New providers/models require a supported adapter, security review, billing verification, and explicit allow-list changes before routing.
- Media scope is image generation and one fixed masculine Great Sage voice: Deepgram Flux Cliff (flux-cliff-en). Video generation and voice selection are out of scope.
- Preserve the existing Python + SQLite + same-host architecture. Do not introduce a gateway sidecar, LocalAI, Bifrost, or a database migration without a separately reviewed requirement.
- Wispbyte is the only production host. A push or merge to main can trigger automatic pull/restart and the repository's Docker image publishing workflow.
- Never push directly to main, merge, deploy, restart, change production configuration, apply migrations, change the database path, or rotate/change MASTER_KEY without explicit release approval.
- Keep the Cloudflare OAuth Worker workflow manual-only. Do not deploy to Cloudflare Pages/Workers, Vercel, Render, Railway, or another host.
- Never expose secrets, OAuth credentials, Wispbyte console output, internal IPs, or internal ports. Do not delete old branches, repositories, backups, or legacy infrastructure before production acceptance.

## Current architecture map

| Area | Main responsibility | Review focus |
|---|---|---|
| main.py | Startup, dependency checks, extension loading, bot lifecycle | Deterministic startup, graceful shutdown, safe logging |
| bot/ | Discord commands, Components V2, chat, media, games, reminders, privacy and HTTP handlers | UX consistency, permissions, error replies, interaction expiry |
| core/ | Provider adapters, AI gateway, billing policy, encrypted credentials, SQLite, limits, templates | Isolation, retries, quota safety, migration compatibility |
| website/ | Public site, dashboard pages, styles, scripts and assets | Authentication, mobile UX, accessibility, copy accuracy |
| worker_gateway.ts | Separate OAuth Worker path | Keep manual-only; verify only when explicitly approved |
| tests/ | Python tests, website checks and TypeScript Worker tests | Real SQLite lifecycle, API contracts, regression coverage |
| .github/workflows/ | Tests, Docker build/publish, provider discovery and manual Worker deploy | Release triggers and exact-head checks |
| docs/ and root guides | Architecture, operations, provider policy and contributor guidance | One accurate source of truth; no stale instructions |

## Phased implementation

### Phase 0 — Repository baseline and release safety

**Goal:** Every change starts from a known commit and cannot accidentally become a production release.

- Re-read the recursive Git tree, recent commits, all open PRs, exact-head CI, docs index and live site before each engineering pass.
- Keep one focused branch/PR per coherent phase. Review the full diff and compare the branch with current main before proposing a merge.
- Treat main pushes as production events because Wispbyte auto-pulls/restarts and the Docker workflow publishes images.
- Keep Worker deployment manual-only and require explicit release approval.
- Record current branch, base SHA, head SHA, CI run IDs, deployment evidence and unresolved acceptance gates in the Notion engineering program.

**Acceptance:** No direct main pushes; every PR identifies its exact head and its validation evidence; no stale CI is represented as current.

### Phase 1 — Privacy, data lifecycle and credential revocation

**Goal:** Export and deletion match the actual SQLite schema and all account-owned data.

- Maintain an explicit inventory of every user-linked table and metadata key.
- Export useful user data and non-secret credential metadata; never export API keys, ciphertext, nonces, session hashes, CSRF tokens, OAuth verifiers or refresh/access tokens.
- Delete dashboard sessions, local OAuth state, provider credentials, personal settings, chat history, usage, reminders, profiles, notes, games, votes, and personal marketplace actions.
- Remove or anonymize user-created template/character content without leaving orphaned marketplace references. Preserve other users' reviews/favorites/reports/install history where possible, while removing the deleted user's identity and content.
- Clear server routing references to a deleted personal credential owner without deleting unrelated guild configuration.
- Test deletion against a real in-memory SQLite database built from the production schema, not only mocked SQL calls.
- Verify that local OAuth credentials and PKCE markers are deleted with the account. Do not describe this as provider-side token revocation; users manage any provider-issued keys or account access with that provider.

**Acceptance:** SQLite integration tests prove deleted user/session/key records are gone, other users' data remains, no marketplace references are orphaned, and secrets never appear in exports. Authenticated OAuth deletion still requires a test-account acceptance cycle.

### Phase 2 — Provider discovery, catalog and billing policy

**Goal:** Discover broadly without silently enabling unsupported or paid services.

- Refresh upstream provider/model metadata on the scheduled six-hour cadence and show the last-sync time in setup and the dashboard.
- Distinguish discovered providers, providers with native adapters, and verified Free allow-listed models.
- Keep discovery snapshots read-only and validate their schema before display.
- Escape all upstream provider names, labels and billing metadata before rendering them in Discord or the website.
- Ensure Paid-mode model search includes paid catalog entries; Free mode continues to enforce the curated allow-list.
- Keep billing classification account-dependent and explicitly label unknown or unverified billing.
- Add provider adapters only after current official API docs, auth, request/response schemas, limits, error handling and billing terms are checked.

**Acceptance:** Discovery refresh tests pass; malformed/stale snapshots degrade gracefully; no discovered model becomes routable or Free by discovery alone; Free/Paid policy tests cover every routing entry point.

### Phase 3 — AI gateway, credentials, quotas and failover

**Goal:** Every request uses the correct credential and stays within its intended budget.

- Preserve personal-key priority and isolation. Never silently fall back from a corrupt/rejected personal key to the operator's shared key.
- Support multi-key rotation, promotion, disable/remove and truthful health status.
- Keep operator-global routing Discord-only, Free-only and separately capped by request, token and concurrency limits.
- Add operator-wide daily media ceilings as well as per-user ceilings for shared image and voice credentials.
- Make quota reservations atomic, idempotent where possible, UTC-day safe, and refunded on failed provider generation or Discord delivery where appropriate.
- Keep provider failover bounded and avoid retrying non-idempotent paid operations after output has begun.
- Ensure revoke, mediareset, setup revocation and dashboard key removal delete both legacy and managed credential records.
- Keep usage analytics honest: provider-reported token usage only; no invented cost estimates.

**Acceptance:** Tests cover personal/shared precedence, corrupt keys, failed requests, quota ceilings, refunds, midnight boundaries, reset/revoke, Paid-mode boundaries and failover recovery.

### Phase 4 — Image generation and Great Sage voice

**Goal:** Both media commands produce a valid, usable Discord attachment and fail clearly.

- Image providers: validate HTTP status, JSON schema, base64/URL payload, MIME type, image signature, byte size, timeout and Discord attachment limits before reporting success.
- Ensure temporary image URLs are fetched safely and provider response errors are translated into useful, secret-free messages.
- Great Sage voice stays pinned to Deepgram Flux Cliff (flux-cliff-en) with consistent masculine identity and deliberate, intelligible pacing.
- Validate TTS response MIME/audio signatures, non-empty payload, duration/size and Discord attachment delivery.
- Add provider contract fixtures and failure tests for malformed payloads, rate limits, exhausted quota, timeout, provider outage and Discord upload rejection.
- Never add video generation or a voice picker.

**Acceptance:** Unit/contract tests pass; live image generation and real audio playback are verified in Discord using approved test credentials; voice clarity is accepted by listening, not inferred from a successful HTTP response.

### Phase 5 — Discord product UX and community features

**Goal:** Commands, panels and interactions feel consistent and recover safely.

- Audit every slash command, prefix command, context menu, modal, persistent view and custom ID for ownership, permissions, expiry, response/defer timing and safe error replies.
- Standardize Components V2 layouts, back navigation, confirmations, ephemeral/private behavior, loading states and disabled/unavailable states.
- Make setup the coherent entry point for AI, image and Great Sage voice providers; keep discovery results separate from selectable/verified adapters.
- Verify /server, /mod, /support, /settings, /privacy, /keys, /revoke, /mediareset, /imagine and /speak.
- Audit all ash actions GIF delivery paths, webhook lifecycle and reply fallback. A provider success log must not precede actual Discord delivery.
- Audit games, reminders, quizzes, arena, characters, lore, catch-up and community moderation for permission checks, race conditions, restart persistence and message cleanup.
- Keep command documentation and Discord command registration synchronized.

**Acceptance:** Offline interaction tests plus an authenticated Discord test-server checklist covering each command family, permissions, expiry, message delivery and restart recovery.

### Phase 6 — Website, dashboard and OAuth

**Goal:** The public site is accurate and private account workflows are understandable and secure.

- Keep signed-out pages clearly gated; do not display authentication failures as provider outages.
- Keep OAuth PKCE, state binding, one-time callback use, secure cookies, session expiry, refresh-token serialization and CSRF validation.
- Ensure every mutating dashboard endpoint authenticates the session and validates CSRF; verify user ownership at the data layer.
- Test provider catalog, model search, backup keys, Free/Paid mode, health, quota, attempt history, usage insights and fallback recommendations.
- Keep Template Marketplace/Studio preview-first, schema-validated, credential-free and safe against SSRF, privilege escalation and unsafe Discord permissions.
- Verify My Servers read/write boundaries and server permission checks.
- Polish responsive layouts, keyboard navigation, accessible labels/focus states, contrast, empty/loading/error states, canonical URLs, sitemap/robots and asset loading.
- Keep the public status page explicit about what it does not monitor. Image/TTS provider delivery must not be implied healthy if it is not probed.

**Acceptance:** Signed-out state, Discord OAuth login/logout, session expiry, CSRF rejection, per-user isolation, mobile and keyboard flows pass in an authenticated browser session.

### Phase 7 — Startup, storage, backup and operations

**Goal:** The single-host deployment survives restarts and failures without losing data or exposing secrets.

- Build runtime dependencies into the deployment image rather than depending on ad-hoc production-time package installation.
- Pin and audit dependency versions; verify Python distribution/import-name mapping.
- Verify SQLite lives on the persistent Wispbyte volume and that WAL/checkpoint/backup behavior is understood. Do not change the DB path.
- Document encrypted backup creation, retention, off-host handling, restore procedure and a periodic restore drill. Never back up secrets into public artifacts.
- Verify MASTER_KEY persistence and backup recovery without changing or rotating it.
- Add graceful shutdown, database close/checkpoint, task cancellation and bounded network timeouts.
- Keep health and readiness distinct; status checks should not reveal internal configuration.
- Review Docker build context, image contents, user permissions, writable paths and release tags.
- Confirm which workflow pushes Docker images and which actions trigger Wispbyte restarts.

**Acceptance:** A controlled backup/restore drill and restart-persistence test succeed on a non-production test copy; no production DB or secret changes occur during code-only work.

### Phase 8 — Security and repository quality

**Goal:** Reduce attack surface and keep the project maintainable.

- Review authentication, authorization, session handling, SSRF, path traversal, HTML injection, prompt injection, secret redaction, rate limits and abuse controls.
- Review Discord permissions and high-impact actions (template installs, moderation, key revocation and shared routes).
- Add regression tests for each confirmed finding and document residual risks.
- Keep a supported Python/Node version policy and lockfile strategy; remove unused dependencies only after import/use analysis.
- Keep assets traceable to sources and licenses; remove duplicates only after runtime-reference and rollback checks.
- Archive old branches/backups only after release acceptance and explicit approval.
- Keep docs and code aligned: README, docs index, project map, provider policy, operations, command reference, privacy/terms, changelog and roadmap.

**Acceptance:** Security review findings are triaged with evidence; tests, website checks, TypeScript checks and Docker build pass on the exact PR head; no legacy resource is deleted prematurely.

### Phase 9 — Live acceptance and controlled release

**Goal:** A release is accepted based on observable behavior, not only CI.

- Validate current PR head and merge base; rerun all CI after the last source change.
- Confirm exact Wispbyte deployed SHA and successful deployment status through read-only MCP status/deploy history.
- Confirm healthz and readyz, bot online, dashboard OAuth, personal BYOK, Free/Paid boundary, shared-route caps, image attachment delivery and Great Sage audio playback.
- Verify reminders, keys, profiles, templates and sessions persist after a controlled restart.
- Check the public site, status page, legal pages and mobile layout.
- Merge only after the user explicitly approves the release. A merge to main is a production release.

**Acceptance:** All release gates have dated evidence and the user has approved the specific PR/commit to merge.

## Recommended priority order

| Priority | Work | Why it comes first |
|---|---|---|
| P0 | Privacy deletion/export integration tests and complete credential reset/revocation | Prevent retained sessions, keys or personal records after a deletion request |
| P0 | Shared media quota, reservation/refund and owner-key revocation tests | Limit provider cost and prevent orphaned shared credentials |
| P0 | Exact-head CI and current-main reconciliation for PR #46 | Do not release unverified code |
| P0 | Wispbyte deployment SHA and restart-persistence verification | Prove what is actually running before any release |
| P1 | Authenticated Discord acceptance for setup, chat, image, TTS, support/mod/settings and games | CI cannot exercise real Discord permissions, interactions or attachments |
| P1 | Authenticated dashboard OAuth/CSRF/user-isolation acceptance | Public HTTP 200 does not prove private workflows |
| P1 | Backup/restore drill and startup hardening | Reduce risk of a single-host outage or data loss |
| P1 | Public privacy/terms/status and command-reference alignment | Avoid inaccurate product and billing promises |
| P2 | Accessibility, responsive polish, performance and asset optimization | Improve the experience after correctness/security gates |
| P2 | Branch/archive cleanup and optional infrastructure consolidation | Defer destructive cleanup until rollback and release are proven |

## Recommended architecture decisions

1. **Keep the current in-process gateway.** Do not add Bifrost or LiteLLM just to centralize routing; the current direct-adapter design already has the needed provider isolation and policy boundaries.
2. **Keep SQLite on the persistent Wispbyte volume.** Back up and test restore before considering another database. D1 is a separate legacy OAuth path, not a reason to migrate production data.
3. **Keep provider discovery read-only.** A catalog entry is not an adapter, a free-tier guarantee, or permission to route traffic.
4. **Keep dashboard BYOK isolated.** Dashboard inference must always use the signed-in user's own credentials.
5. **Keep media deliberately small.** Improve image payload validation and Great Sage TTS delivery; do not add video or multiple voices.
6. **Use Cloudflare products only when a concrete requirement justifies them.** Workers AI is already an image-provider option. AI Gateway could be evaluated later for provider observability/rate controls, but should not be introduced without reviewing cost, data handling and operational impact. Do not deploy new Cloudflare resources as part of routine polish.
7. **Prefer observable, reversible changes.** Add tests, logs without secrets, health checks and rollback notes before changing runtime behavior.

## Current verification limits

- GitHub CI validates offline Python tests, website assets/links, Worker TypeScript tests/typecheck, dashboard JavaScript syntax and Docker builds. It does not prove authenticated OAuth, live provider billing, real Discord delivery or Wispbyte persistence.
- Public HTTP 200 and a healthy status page prove page/service response at the time checked, not full product acceptance.
- Wispbyte MCP read-only deployment verification can be performed only while its AI pass is active. Never substitute console output for deployment evidence.
- A queued, stale or failed workflow is not a passing check. Record the exact head SHA and run IDs for every release candidate.

## Continuous engineering cadence

Each engineering pass should: re-read current main/PRs/tree/docs/site; select the highest-impact confirmed defect; implement one coherent change on a branch; add regression tests and docs; run exact-head CI; update this roadmap and the Notion engineering program; and leave merge/deployment decisions to the user. If no safe code change is justified, do a read-only audit and report blockers rather than creating speculative work.

## Latest implementation note — automatic discovery UX

- /setup shows the latest indexed provider/model counts and a separate discovery browser.
- Provider search now also searches discovered model IDs and provider metadata. Results with an existing native adapter open the current setup path; discovered providers without an adapter are explicitly marked as not integrated and cannot be connected or routed.
- Discovery data remains informational. It never enrolls a model into FREE_MODELS, verifies account billing, or silently changes provider/model/billing mode.
- Mistral is Paid-mode only: official Mistral documentation says Free mode has no API usage. The provider guide now describes the API allowance / prepaid-credit requirement and HTTP 402 billing failures.
- Current PR: [#46](https://github.com/resheeruu/AshenAI/pull/46), branch `fix/full-audit-auto-provider-discovery`, base `main` at `61e77e62e4266f1cffcd96cee95cbd82d198f585`.
- Current PR head: `2aa210c36ed84222901057f6852c3c81e5028269`; PR #46 remains open, mergeable and unmerged against main `61e77e62e4266f1cffcd96cee95cbd82d198f585`. Exact-head Python (702 tests) and TypeScript Worker checks passed; the Docker PR build is still running. Graphify review is unavailable because its monthly allowance is exhausted.
- The main-only `/mediareset` regression test is included in PR #46. Duplicate PR #47 is closed as superseded.
- Wispbyte MCP access is active again. Read-only deploy history confirms production is running `main` at `61e77e6`; the corresponding push deploy completed successfully, including restart. The server is currently running with approximately 56.6 MB RAM used out of 512 MB and 556.6 MB disk used out of 1 GB. No console output, secrets or internal address are included in this record.
- The production environment reports the configured image and Great Sage voice credentials are present, but their values remain secret and actual provider billing/attachment delivery has not been exercised. The live public provider-catalog API returned HTTP 200 with 27 providers / 81 model records and discovery-only policy.
- A deeper privacy review found template rollback snapshots could retain original deleted-owner content. PR #46 now scrubs installation snapshots, makes removed template tombstones private, and defers the long-running Discord deletion confirmation response.
- No production release action is authorized by these source changes.

## Setup billing-visibility hardening

- All Discord setup model selection paths use the same per-user billing-mode filter: Components V2 /setup, legacy provider selection and OpenRouter pasted-key selection.
- Free mode exposes only the verified Free allow-list. Providers with no Free allow-listed model show an explicit Paid-mode opt-in message and no misleading model dropdown.
- Paid mode can browse curated and discovered models, but server-side SetupModal and gateway policy still enforce the user's selected billing mode before testing or saving credentials.
- Regression tests cover Free/Paid model visibility and the existing provider/model search path.
## Latest privacy and live-site audit additions

- Deleted marketplace templates are private tombstones, not public marketplace cards. Their guild installation rollback snapshots are overwritten with the neutral tombstone JSON so original private prompts/configuration are not retained there.
- `/deletedata` defers the component interaction before long-running cleanup and updates the original ephemeral confirmation when complete.
- The live Providers UI defect is now traced: deployed `providers.js` requests the public catalog and two authenticated personalization endpoints in one `Promise.all`, so a signed-out 401 hides public discovery. PR #46 splits those requests and treats the 401 as a personalization sign-in notice; the fix is not live until release.
- Current Wispbyte MCP access is read-only unavailable until the free-server AI pass is renewed. Do not infer the live deployed SHA or restart state.
## Phase 31 — automated discovery PR validation

- Provider-intelligence refreshes create review PRs rather than pushing metadata directly to main.
- Because GitHub suppresses automatic `pull_request` workflows for PRs created with `GITHUB_TOKEN`, the refresh workflow explicitly dispatches `tests.yml` against the generated branch.
- The automation never dispatches `docker.yml`, whose manual workflow path publishes the Docker image.
## Phase 32 — repository security maintenance

- Weekly grouped Dependabot updates cover Python, npm and GitHub Actions dependencies.
- CodeQL v4 scans Python and JavaScript/TypeScript with the security-extended query suite on main pushes, pull requests, weekly schedule and manual dispatch.
- Acceptance remains pending the first CodeQL workflow result and review of any findings. A configured scan is not a clean scan.
- Daybreak's separate security workspace currently denies access, so its scanner cannot be used until access is restored.
## Phase 33 — atomic privacy deletion

- `/deletedata` now executes its local cleanup as one SQLite transaction, including credential removal, owned-template tombstoning, installation snapshot scrubbing, and anonymization of community references.
- Any local SQL failure rolls back the full local cleanup. The Discord confirmation reports incomplete deletion rather than a false success; remote OAuth revocation may have already succeeded and is disclosed as uncertain.
- In-memory SQLite tests verify successful lifecycle behavior and rollback on an injected SQL failure.
## Phase 35 — explicit OAuth initiation security

- CodeQL found a high-severity user-controlled security-check bypass in the Providers dashboard: the URL parameter `connect=openrouter` could automatically begin OpenRouter authorization.
- The dashboard now treats URL/session-storage intent only as a provider preselection and explanatory prompt. Provider authorization starts only after the user explicitly clicks the OAuth button.
- A regression test protects the explicit-click requirement. The remediation remains pending a fresh CodeQL run and alert review.
## Phase 36 — security scan acceptance checkpoint

- The explicit-click OAuth remediation passed a fresh CodeQL v4 scan: no new alerts were reported in code changed by PR #46.
- 704 Python tests, TypeScript checks, the Docker PR build and the Cloudflare Worker PR preview build passed at the verified code-bearing head.
- Continue to review any pre-existing default-branch alerts; the PR check result is not a zero-alert guarantee for the entire repository.
## Phase 37 — least-privilege discovery CI dispatch

- Automated provider refreshes now use the repository_dispatch event to start validation on the generated PR branch. Both Python and TypeScript test jobs check out the exact branch supplied in the event payload.
- This avoids granting the provider refresh workflow actions:write; its existing contents:write permission is sufficient to create the dispatch event.
- The automated refresh path never dispatches the Docker image-publishing workflow.


## Current engineering checkpoint — 19 December 2026

This checkpoint supersedes older PR/live-host snapshots earlier in this document. Keep historical notes for audit context; use this section for the current website engineering pass.

### Standing merge instruction

The user has instructed: “always merge when released.” Treat this as standing permission to squash-merge PRs after exact-head tests, security analysis, build validation and code review pass. Merging to `main` triggers Wispbyte's configured automatic pull/restart and is therefore a production release. Do not separately invoke manual Wispbyte deploy/restart actions without explicit approval. Verify deployment read-only; do not read or share console output.

### Recently merged

- PR #58 — daily Usage Insights summary, invalid-metric normalization, accessible quota progress indicators and responsive provider-status table. Merged.
- PR #60 — populate the Question of the Day channel selector from the permission-checked text-channel list and restore the saved selection. Merged.
- PR #59 — safe DOM rendering for My Servers, Discord CDN-only HTTPS icons, defensive member counts, encoded guild links, sanitized access/error states and regression coverage. Merged.
- Exact-head validation for PRs #58–#60 passed Python tests (721 on the later code-bearing heads), TypeScript typecheck/Worker tests, Docker build and CodeQL.

### Current open PR

- PR #61 — repository-wide static image accessibility regression contract. It requires explicit alt text, intrinsic width/height, and lazy loading for non-decorative content images.
- A read-only audit of all 29 website HTML files found 17 static image tags; all currently meet the contract.
- The image-contract code/test head passed 723 Python tests, TypeScript typecheck/Worker tests and the Docker build; CodeQL was still running at that point. This later documentation-only commit requires a fresh exact-head CI run before merge. The Vercel preview check is an external build-rate-limit failure, not an application test or production deployment.

### Wispbyte release state

A read-only Wispbyte deployment-history check after the merges showed the newest main commit queued for the next hourly deployment window. Earlier commits were skipped because a newer commit superseded them. The merged source must not be described as live until a later read-only check confirms the deployed SHA and successful deployment status. No manual deploy or restart was invoked; no console output was read.

### Remaining acceptance gates

- Authenticated Discord OAuth, session expiry, CSRF rejection, account isolation and dashboard mutation journeys require an owner-controlled authenticated browser session; current public Firecrawl checks were signed out.
- Live image generation and actual Great Sage audio playback remain unverified. Keep Deepgram Flux Cliff (`flux-cliff-en`) as the one masculine voice; video generation and voice selection remain out of scope.
- Verify the newest Wispbyte deployed SHA and status through read-only deploy history while the AI pass is active.
- Backup/restore and restart-persistence checks must use an isolated copy. Do not modify production database path/data or `MASTER_KEY`.
- Wispbyte remains the only production host. Do not deploy to Vercel, Cloudflare Pages/Workers, Render or another host.

## Engineering checkpoint — 19 December 2026 (latest)

This checkpoint supersedes older open/merged PR and deployment snapshots in this document.

### Merged changes
- PR #58: Usage Insights daily summary, metric normalization, accessible quota indicators and responsive provider-status table.
- PR #60: Question of the Day channel selector is populated from permission-checked server text channels and restores the saved selection.
- PR #59: My Servers uses safe DOM rendering, trusted HTTPS Discord CDN icons, defensive member counts, encoded guild links and sanitized error states.
- PR #61: repository-wide static image accessibility contracts (alt text, intrinsic dimensions and lazy loading for non-decorative content images).
- PR #62: Great Sage TTS uses the fixed Deepgram Flux Cliff voice at 0.75 speed, retains expressivity default 0 and explicitly enables loudness normalization.
- PR #62 validation: 722 Python tests passed; TypeScript tests/typecheck, Docker image build and CodeQL all passed before squash merge.

### Release and live acceptance
- Main now contains PR #61 and #62. Wispbyte read-only deployment history shows the newest main SHA queued; do not claim it is live until a later read-only check confirms a successful deployed SHA.
- No manual Wispbyte deploy or restart was invoked. Wispbyte remains the only production host.
- Real Great Sage playback, audible clarity, image generation, authenticated Discord OAuth/dashboard mutation journeys and restart persistence remain live acceptance gates. Offline tests cannot prove sound quality or image-provider availability.
- Use only owner-controlled test accounts and isolated copies for destructive tests. Do not modify the production database path/data or MASTER_KEY; never read or share console output.
- Standing user instruction: merge release-ready PRs after exact-head tests, security checks, Docker build and review. A merge to main triggers Wispbyte's configured automatic deployment/restart; do not separately invoke manual deploy/restart actions without explicit approval.
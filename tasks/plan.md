# AshenAI — active engineering and release checklist

> **Latest reconciliation — 25 December 2026 (after PR #114)**
>
> - Canonical repository: `AshenAI-Project/AshenAI`; current main after merge: `07061f3ec48161061a28d808ce28ae57e8eec8db`.
> - PR #114 merged: `ashenai-devtools` skills-only ChatGPT/Codex plugin, local marketplace metadata, branded assets, and Autopilot validation/package workflow. PR CI passed Python tests, TypeScript tests, CodeQL, Docker build, and plugin validation/package. The validated ZIP artifact was uploaded.
> - Post-merge main CI: Python/TypeScript tests, Docker build-and-push, and plugin validation/package passed. The post-merge CodeQL run was still in progress at this snapshot; refresh before treating it as complete.
> - The main-branch Docker workflow successfully logged in and built/pushed the single-host image after PR #114 merged. This is an image publication, not proof of a Wispbyte deployment.
> - Wispbyte AI Pass is inactive, so deployment history and live SHA cannot currently be checked through the connected Wispbyte service. Do not infer that production is updated; renew access and verify deployment metadata before claiming it.
> - Open PR #112 (legal readiness) remains draft. It is 16 commits ahead and 1 behind current main; legal operator/contact/jurisdiction/subprocessor facts and qualified review remain unresolved. Do not merge or publish legal terms as final.
> - Open PR #113 (worker-runtime dev dependencies) is 1 commit ahead and 1 behind current main. Its historical PR CI passed, but rebase/refresh and exact-head CI are required before merge.
> - Live Discord command, provider image, Great Sage audio, OAuth, dashboard mutation, test-guild, and backup/restore acceptance remain owner-controlled and unverified. Production database, encryption key, secrets, and Wispbyte configuration have not been changed.
>
> This reconciliation supersedes older repository/commit/deployment snapshots below where they conflict. Historical notes remain for audit context.


**Snapshot:** 25 December 2026  
**Repository:** `resheeruu/AshenAI`  
**Production host:** Wispbyte only  
**Current main:** `da9e9bd053972686e50926237f6337b5a11cc2c6`

This is the single active checklist. Historical phase plans, old test totals and prior release snapshots remain in Git history and dated audit reports; they are not current acceptance evidence.

## Completed and merged

- [x] PR #58 — Usage Insights summary, metric normalization, accessible quota progress and responsive provider table.
- [x] PR #59 — safe My Servers rendering, trusted Discord CDN icons, defensive member counts and sanitized states.
- [x] PR #60 — permission-checked Question of the Day text-channel selector and saved-selection restore.
- [x] PR #61 — static website image accessibility contracts.
- [x] PR #62 — fixed Great Sage Deepgram Flux Cliff voice, speed `0.65`, expressivity `0` and loudness normalization.
- [x] PR #63 — release checkpoint and roadmap reconciliation.
- [x] PR #64 — real seven-day Discord bot request metric; bot analytics and dashboard Playground/Template Studio analytics are explicitly distinguished.
- [x] PR #67 — repository hygiene, website public-staging allowlist, and single-host Docker website packaging correction.
- [x] PR #68 — documentation-only checkpoint synchronization after PR #67.
- [x] Current implementation uses the in-process Python provider gateway; no Bifrost/Render sidecar is required for the active Wispbyte path.
- [x] Website and dashboard source are bundled in this repository and staged locally by `core/site_runtime.py`.
- [x] Video generation is out of scope. Great Sage remains one fixed masculine voice; no voice picker.

## Current delivery snapshot — 25 December 2026

### Completed and released
- [x] PR #81 — native in-process provider gateway; Bifrost removed. Release `eda9e48700ee4911fefd99ea75f3622ebde8aa0e`; Wispbyte deployment succeeded.
- [x] PR #88 — reply-rating component interactions defer before SQLite persistence and report safe ephemeral outcomes. Release `34b685919999c787b7847578d06f35efaa7a006f`; Wispbyte deployment succeeded.
- [x] PR #90 — permission-gated moderation commands, guild-scoped case history, 90-day default retention, export masking, deletion anonymization and updated public Privacy Notice. Release `67bd2c12914904a449a8ae9768d812507afebdee`; Wispbyte deployment succeeded.
- [x] Main at `67bd2c12914904a449a8ae9768d812507afebdee`: Python, TypeScript/dashboard syntax, Docker build and CodeQL passed.

### Active implementation
- **PR #91 — Template Studio authorization/recovery:** exact head `f7d3e0ed2a1763f8eb957e7f88552a3a792af1c7`, base current main. Exact-head Python, TypeScript/dashboard syntax, CodeQL and Docker passed. Owner-controlled Discord test-guild acceptance remains.
- **PR #83 — provider logo fallback:** green on its historical exact head, but stacked on the old provider branch; rebase and revalidate before merge.
- **PR #76 — accessibility/mobile:** green on its historical exact head, but base is stale and its Template Studio page overlaps PR #91; rebase and validate the combined page.
- **PR #77 — provider-intelligence PR fallback:** green on historical exact head; rebase and review workflow-only change.
- **PR #78 — legal readiness / Apache-2.0:** draft only. Owner legal identity, privacy contact, verified subprocessor list, retention schedule and jurisdiction-specific review are unresolved.
- **PR #85 — SQLite backup/restore and site staging:** stacked on old moderation branch. Exact historical CI was green, but code review found stale destination-sidecar and source-sidecar symlink gaps. Isolated fix commit `a6e57d7094b5d55c6695156e41bf71ce9b331717` is prepared; rebase and rerun CI before merge.
- **PRs #74/#75:** stale docs/provider snapshot; refresh or close, do not merge as-is.
- Superseded PRs #79/#80/#82/#84/#86/#87/#89 were closed without merge.

### Remaining acceptance gates
- [ ] PR #91 owner-controlled test-guild acceptance for Manage Server, bot permissions, CSRF, preview/apply, partial failure and rollback.
- [ ] Rebase and exact-head CI for PRs #76/#77/#83.
- [ ] Rebase PR #85 with the sidecar-safety fix; test backup/restore only against temporary databases. No production DB backup or restore has been run.
- [ ] Reconcile legal/third-party asset licensing and owner identity/contact details; do not treat draft terms as legal approval.
- [ ] Refresh provider-intelligence metadata from current upstream evidence; discovery alone must never grant routing or Free eligibility.
- [ ] Complete real Discord acceptance for moderation commands, interaction callbacks, media attachments/audio, and restart persistence.
- [ ] Complete authenticated OAuth/dashboard journeys, account isolation, credential reset/revocation, Marketplace and Studio acceptance.
- [ ] Confirm current Wispbyte deployed SHA and production health using read-only deployment metadata; never read console output.
- [ ] Complete backup storage location and restore drill using an isolated copy only.
- [ ] Review all remaining CodeQL/dependency/supply-chain findings and close every documented acceptance gate.

## Legacy infrastructure retirement — do not delete yet

- [ ] Inventory the deployed legacy Cloudflare Workers, callback traffic, D1/KV records and any external consumers.
- [ ] Confirm all OAuth users and credentials have a safe migration/revocation path before retiring the Worker or its D1/KV resources.
- [ ] Only after owner-approved migration and a verified Wispbyte-only callback path, remove the legacy Worker deployment workflow/configuration and then retire the Cloudflare resources.
- [ ] `worker_gateway.ts`, `wrangler.toml`, `gateway_oauth.py` and the D1 migration are intentionally retained pending that review; they are not part of the active Wispbyte runtime.

## Repository hygiene

- [x] Remove unused website ZIP exports while retaining `website/ashenai-assets.zip`, which is required by Docker, CI and Discord emoji extraction.
- [x] Keep the bundled website source in the Docker context because `SINGLE_HOST_MODE=1` requires it; exclude design drafts/docs and assert the required pages during image build.
- [x] Add tests that prevent README/reference/prototype pages from entering the public site staging allowlist.
- [x] Align Great Sage voice configuration, docs and speech normalization at `0.65`.
- [x] Replace duplicated/stale task snapshots with this active checklist.
- [ ] Prune merged and superseded Git branches after verifying their PR merge state; retain `main` and any genuinely unmerged work until reviewed.
- [ ] Review old root-level historical audit reports and keep their historical/superseded labels intact.

## Production safety rules

- Wispbyte is the only production host. Do not deploy to Vercel, Cloudflare Pages/Workers, Render or another host.
- Merging a release-ready PR triggers Wispbyte's configured automatic deployment/restart. Do not separately invoke manual deploy/restart without explicit approval.
- Never alter the production database path or data, rotate `MASTER_KEY`, or expose secrets.
- Do not inspect or share Wispbyte console output.
- Do not claim live provider behavior from offline tests or public HTTP 200 checks.

## Active phase — moderation privacy and retention (25 December 2026)

- [x] Rebase manual moderation foundation onto current main.
- [x] Keep case history guild-scoped and permission-gated.
- [x] Add configurable finite retention: 90-day default, bounded to 1–3,650 days.
- [x] Export associated moderation cases with other participant identity masked.
- [x] On confirmed data deletion, anonymize affected case participants and clear reason/metadata while retaining limited guild/action/time context.
- [x] Update public Privacy Notice and moderation runbook.
- [ ] Exact-head CI: Python, TypeScript/dashboard syntax, CodeQL and Docker.
- [ ] Owner-controlled test guild acceptance.
- [ ] Owner legal review of actual retention setting and legal notice before public launch.


## Active phase — dashboard authorization and Template Studio recovery (25 December 2026)

- [x] Rebase PR #82's implementation onto current main after releases #81, #88 and #90.
- [x] Cover current Discord guild membership/Manage Server authorization, malformed IDs, bot membership and CSRF checks.
- [x] Harden snapshot recovery after a newly created Discord resource cannot be deleted and its first snapshot write fails.
- [x] Show created resource IDs and require manual cleanup when rollback state cannot be durably saved.
- [x] Add `docs/TEMPLATE_INSTALLATION_SAFETY.md` and documentation regression coverage.
- [ ] Exact-head Python, TypeScript/dashboard syntax, CodeQL and Docker checks.
- [ ] Owner-controlled test-guild acceptance for permissions, installation, rollback and failure recovery.


## Active phase — dashboard provider branding fallback (25 December 2026)

- [x] Verify `provider-icons.js` loads before `providers.js` on the provider setup page.
- [x] Use the shared local provider icon registry with accessible alt text and safe textual fallback.
- [x] Add regression tests for missing/known provider marks.
- [x] Document registry and attribution expectations.
- [ ] Exact-head Python, TypeScript/dashboard syntax, CodeQL and Docker.
- [ ] Mobile browser acceptance and asset attribution review.


## Active phase — website accessibility and mobile polish (25 December 2026)

- [x] Honor reduced-motion preference on homepage smooth scrolling.
- [x] Use contrast-safe light-theme accent text without changing brand button fills.
- [x] Keep visible keyboard focus for dashboard form controls.
- [x] Add a main landmark to status page and correct guide heading levels.
- [x] Add accessible names to Template Studio import and rollback controls while preserving PR #91 recovery behavior.
- [x] Improve mobile hero and phone mockup sizing.
- [x] Add optional deterministic desktop/mobile visual baseline capture.
- [ ] Exact-head Python, TypeScript/dashboard syntax, CodeQL and Docker.
- [ ] Manual keyboard, reduced-motion, contrast and mobile screenshot acceptance.


## Active phase — provider-intelligence automation reliability (25 December 2026)

- [x] Handle PR creation permission failures without failing the snapshot refresh.
- [x] Emit a workflow-summary compare URL and branch name.
- [x] Dispatch validation against the exact snapshot branch.
- [x] Keep Free eligibility and routability manual-review only.
- [ ] Exact-head Python, TypeScript/dashboard syntax, CodeQL and Docker.
- [ ] Verify the next scheduled refresh.


## Active phase — SQLite backup/restore and site staging safety (25 December 2026)

- [x] Add WAL-aware SQLite online backup, integrity verification and restrictive permissions.
- [x] Require explicit offline restore confirmation and preserve a pre-restore copy.
- [x] Reject symlinked SQLite source sidecars and stale destination sidecars before overwrite.
- [x] Add regression coverage for WAL data, symlinks, overwrite, rollback and last-known-good website staging.
- [x] Add backup/restore runbook and update single-host deployment instructions.
- [ ] Exact-head Python, TypeScript/dashboard syntax, CodeQL and Docker.
- [ ] Isolated temporary-database restore drill; never use production DB for tests.
- [ ] Owner chooses protected backup storage and retention before enabling production backups.


## Active phase — provider credential storage limits (25 December 2026)

- [x] Count disabled credentials toward the maximum of five saved keys per provider.
- [x] Reject duplicate disabled keys before encryption/storage.
- [x] Keep default routing list limited to enabled keys; explicit management reads may include disabled entries.
- [x] Add regression tests and credential lifecycle guide.
- [ ] Exact-head Python, TypeScript/dashboard syntax, CodeQL and Docker.
- [ ] Verify user key reset/revocation and owner-only shared media key reset in a test account.


## Current delivery snapshot — 25 December 2026 (reconciled)

### Merged and verified in GitHub
- [x] PR #81 — native in-process provider gateway; Bifrost removed.
- [x] PR #88 — reply-rating interactions defer before SQLite persistence.
- [x] PR #90 — manual moderation, 90-day default retention, export masking and deletion anonymization.
- [x] PR #91 — Template Studio guild authorization and partial-install recovery.
- [x] PR #92 — shared provider-logo fallback.
- [x] PR #95 — website accessibility and mobile layout.
- [x] PR #98 — provider-intelligence snapshot PR-creation fallback.
- [x] PR #101 — WAL-aware backup/restore with sidecar safety.
- [x] PR #104 — Apache-2.0 license and package metadata.
- [x] PR #105 — disabled credentials count toward the five-key cap and duplicate detection.
- [x] Main `d959083d2aa72c42f921bd54a470ed8db7aa9fb9` passed Python, TypeScript/dashboard syntax, Docker and CodeQL.

### Production deployment
- [ ] Wispbyte deploy for `d959083` is queued; last successful deployment is `8cf549e`. Server is running, but current main is not confirmed live. Do not restart manually or claim deployment success until read-only history reports the exact SHA.
- [x] Wispbyte remains the only production host.

### Only open PR
- **PR #106 — legal readiness draft:** exact head `d2a241be46706249abb337120426c653f23d90f2`; all exact-head checks passed. Keep draft pending verified owner identity, privacy contact, jurisdiction, complete subprocessor list and qualified legal review.

### Remaining acceptance
- [ ] Owner-controlled Discord guild permission/CSRF/Template Studio apply/rollback tests.
- [ ] Moderation command and privacy export/deletion tests with test accounts.
- [ ] Real image generation and Great Sage audio playback acceptance.
- [ ] Provider discovery, personal/shared credential isolation, reset and upstream revocation tests.
- [ ] OAuth/session/account isolation and dashboard Marketplace/Studio/My Servers end-to-end tests.
- [ ] Keyboard, contrast, reduced-motion and mobile screenshot acceptance.
- [ ] Isolated temporary DB/site backup-restore drill; owner selects protected backup storage and retention.
- [ ] Complete legal identity/subprocessor/jurisdiction review; do not claim legal compliance before signoff.
- [ ] Final security/dependency audit and zero unresolved high/critical findings.


## Active phase — Great Sage Flux TTS contract coverage (25 December 2026)

- [x] Verify official Deepgram Flux TTS Cliff model and male locale.
- [x] Pin test coverage for exact `/v2/speak` URL, `flux-cliff-en`, MP3, speed 0.65, expressivity 0 and volume normalization.
- [x] Document official voice catalog and fixed single-voice boundary.
- [ ] Exact-head Python, TypeScript/dashboard syntax, CodeQL and Docker.
- [ ] Live credential-backed Discord playback acceptance.


## Discord response editing — PR #110

- [x] In-place Regenerate and Shorter implementation with ephemeral staging.
- [x] Exact message-to-history mapping; older-message context cannot overwrite a newer turn.
- [x] Add nullable history-row and message-group metadata; unique-only timestamp backfill for legacy messages; ambiguous/expired turns fail safely.
- [x] Track and resolve complete multi-message answers; fail closed if a known chunk is missing or not authored by the bot; preserve old chunks on publish failure and clean ephemeral staging on all exits.
- [x] Scoped assistant-history replacement; transient Shorter instruction.
- [x] Regression tests and Components V2 guide update.
- [ ] Exact latest PR-head CI (Python, TypeScript, CodeQL, Docker) green.
- [ ] Owner-controlled live Discord acceptance, including failure preservation and post-restart old messages.
- [ ] Confirm Wispbyte deployment SHA when the AI pass is active.

Draft PR: https://github.com/resheeruu/AshenAI/pull/110


## Current release snapshot — PR #108 on main

- PR #108 merged to main as da9e9bd053972686e50926237f6337b5a11cc2c6; its exact-head Python, TypeScript, CodeQL and Docker checks passed before merge.
- Current main exact-head Python unit tests, TypeScript tests, CodeQL and Docker build are all green.
- The public homepage was fetched live and returned HTTP 200. This confirms page availability only, not bot or provider functionality.
- Wispbyte is the only production host. The read-only Wispbyte connector currently reports its AI pass inactive, so the deployed SHA and deployment history cannot be verified. No console output was read.
- PR #109 is a docs-only snapshot now superseded by this branch's roadmap/checklist reconciliation; close it only after this PR contains the full current-main release record.
- PR #106 remains a draft legal-readiness change on a stale base. It is not mergeable and is blocked on verified operator identity/contact/jurisdiction/subprocessor facts and qualified legal review.
- PR #110 remains draft until its exact latest head passes all CI and receives owner-controlled Discord acceptance.

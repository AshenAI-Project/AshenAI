# AshenAI — active engineering and release checklist

**Snapshot:** 23 December 2026  
**Repository:** `resheeruu/AshenAI`  
**Production host:** Wispbyte only  
**Current main:** `e2d881637c02d3c35e5c14257ac7ea5d26b7dd56`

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

## Verification evidence

- PR #64 exact-head checks: 724 Python tests, TypeScript typecheck/tests, Docker build and CodeQL passed.
- PR #67 exact-head and subsequent `main` push: Tests, Docker image build and CodeQL passed. PR #68 was documentation-only and merged at `0435696cd9a3a8b9b38fc764ef5f078c0411d2f5`.
- The latest completed `main` push evidence is recorded in PR #69's consistency checkpoint; do not reuse older run totals as evidence for the current feature branch.
- A Vercel preview status has failed due to external preview infrastructure/rate limits. Vercel is not a production target and this is not evidence of Wispbyte deployment failure.
- Wispbyte read-only deployment history showed `07370ba` queued. Do not describe it as live until the deployed SHA and success status match.

## Branch review and consistency

- Guide-route and writable-site-runtime branches are superseded by current source.
- The media-reset branch is superseded by current implementation and regression tests.
- Provider-intelligence snapshots remain informational and must not grant Free eligibility or routing.
- Branch deletion requires a separate cleanup action after unique commits and deployed dependencies are reviewed.

## Current implementation PR

- PR #73 consolidates the #71 adapter foundation with the new service-aware provider catalog, Discord/dashboard discovery, provider pagination, native fal.ai FLUX Schnell image adapter, Great Sage speech normalization, exact-input media test tickets, billable-test rate limits, dashboard API timeout handling and Docker login-action v4.
- PR #73 is not merged or deployed. Its exact-head CI and live owner-controlled media/OAuth acceptance are required before release.
- PR #73 implementation commit `41d6ac33c05f46da283bd4662f212c721f73a9ca`: 775 Python tests, TypeScript tests, Docker build and CodeQL passed. The isolated Cloudflare OAuth Worker preview deployed and `/health` returned HTTP 200. Vercel website preview was skipped because the account reached its daily deployment quota.
- PRs #69, #70, #71 and #72 contain work incorporated into PR #73; keep their status unchanged until the consolidated PR has passed validation and the replacement relationship is confirmed.

## Active acceptance gates

- [ ] Confirm Wispbyte's deployed commit SHA and successful status using read-only deployment history.
- [ ] Run an owner-controlled `/speak` test and listen to the actual Discord audio attachment for clarity, pace and audible output.
- [ ] Run an owner-controlled `/imagine` test and inspect the actual Discord image attachment and returned file type.
- [ ] Complete authenticated Discord OAuth and dashboard journeys: provider-key add/test/remove, Playground, Usage Insights, Template Studio, Marketplace, My Servers and server settings.
- [ ] Verify session expiry, CSRF rejection, account isolation and permission-denied guild actions with owner-controlled test accounts.
- [ ] Verify reminders, credentials, profiles, notes and website staging survive restart; perform backup/restore only against an isolated database copy.
- [ ] Review legal date placeholders and privacy/terms language with the owner; do not invent legal dates or publish unapproved claims.
- [ ] Review pre-existing default-branch CodeQL alerts and run an independent security scan when Daybreak access is available.
- [ ] Review provider-intelligence snapshots manually. Discovery metadata is informational only; no unverified provider may become routable or be described as free without evidence.
- [ ] Complete real owner-controlled fal.ai, Cloudflare, Zhipu, and AI Horde image delivery tests, plus Great Sage audio listening acceptance. The source tests do not replace provider credentials or live Discord verification.
- [ ] Complete authenticated dashboard timeout, media setup, and account-isolation acceptance after a preview is available.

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

## Current run evidence — 23 December 2026 (supersedes older status snapshots above)

- Live main: `e2d881637c02d3c35e5c14257ac7ea5d26b7dd56` (full recursive tree: 522 entries; `truncated=false`). Latest commit reverts an unreviewed backup guide. The backup tool/runbook remain in draft PR #85.
- All nine open PRs were individually fetched and their exact-head Tests, Docker build and CodeQL workflow runs checked. All three workflows completed successfully on each current PR head at this checkpoint:
  - #85 `0b9b39a0e33b1fa929d1bd1c2ff26518b961841c`
  - #84 `b0dff66a6c2c58191ed74dacc881b31822ca7f2d`
  - #83 `257bb9cea4b583df69fae550ba5262a81055c0ed`
  - #82 `debe68034ef2ee744ab1e1357d14e4b0ed1acd46`
  - #81 `1e6c69b158fb87a40a8abaac19456bc1490c9f9e`
  - #80 `e811bf696647d27e3cdd6555b178d9ed89760558` (superseded by #81)
  - #79 `4573946ac19adecd3aa4a84644d809833c4656ad` (superseded by #83)
  - #78 `2a5338583c8a14fe593f11b932d9ed91c227f196`
  - #76 `aabbeef7fd7a02668031acad2b190c3e58ab1e9a`
- PR #85's latest head CI passed; the older test count and older head in its PR description are not current evidence. Its operational Wispbyte-volume acceptance remains open.
- Wispbyte AI pass is inactive; read-only deployment history/status is unavailable. Production deployed SHA remains unknown.
- Fresh public homepage fetch on 23 December 2026 returned HTTP 200. This is not proof of authenticated dashboard or media behavior.
- The Cloudflare OAuth Worker deployment workflow is still manual-only (`workflow_dispatch`); it was not invoked. The Docker workflow's PR event builds without pushing; main pushes can publish and trigger the Wispbyte release path.
- No merge, main push, deployment, restart, production setting change, database access/migration or secret/MASTER_KEY change occurred.

### Immediate next actions

1. Review #81 native gateway diff and provider policy, then reconcile stacked #82–#85 bases/diffs.
2. Add moderation case retention/deletion/export requirements before #84 can be accepted.
3. Validate #85 backup and restore in an isolated environment and confirm persistent writable volume semantics without touching production.
4. Rebase/reconcile #76 and #78 against current main; complete legal identity/contact/subprocessor/retention/transfer and asset-provenance review.
5. Restore Wispbyte read-only deployment visibility before claiming the live deployed SHA.
6. Complete owner-controlled `/imagine` attachment and `/speak` audio listening tests; Deepgram Flux Cliff remains the sole Great Sage voice.

No merge is pre-authorized. Obtain explicit approval for each main merge because it is a Wispbyte production release action.

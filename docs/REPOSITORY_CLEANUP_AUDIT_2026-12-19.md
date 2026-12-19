# Repository cleanup audit — 19 December 2026

## Scope

Read-only inventory of the `main` tree, pull requests, branches, build configuration, deployment configuration, task documents, website asset staging and the retained OAuth Worker path. The cleanup PR consolidates documentation, removes two unreferenced website ZIP exports, tightens the website staging allowlist and adds regression tests. It does not alter provider routing, production data or deployment configuration.

## Baseline

- Main was inspected at `07370baea748948391bd7ecc5860c75618188962`.
- The repository tree contained 483 tracked files across 30 directories.
- PR #64 was merged after its exact-head Python, TypeScript, Docker and CodeQL checks passed.
- The post-merge main push passed Tests and Docker; CodeQL was still running at the time of this audit.
- Wispbyte read-only deploy history showed the newest main SHA queued, not yet confirmed live.

## Changes in this cleanup slice

- Corrected README Great Sage pacing from `0.85` to the implementation's pinned `0.75`.
- Replaced duplicated task snapshots with one active checklist in `tasks/plan.md`; `tasks/todo.md` now points to it.
- Consolidated the current roadmap and clearly separated live acceptance from source/CI verification.
- Updated the project map to identify the old Cloudflare Worker and standalone OAuth code as legacy rather than active Wispbyte runtime.
- Removed `website/ashenai-website.zip` and `website/AshenAI_Website.zip`. They are not copied by `core/site_runtime.py`, are excluded from the Docker context, and are not needed by the current source.
- Found and fixed a public-staging allowlist issue: `website/revision/` contained an old prototype page and a README disclosing sample data/unfinished links, while `landing-v2-source.html` was a reference page. The staging allowlist now excludes the whole revision directory and both root reference HTML files; regression tests assert none are copied.
- Retained `website/ashenai-assets.zip`: `main.py`, `.github/workflows/tests.yml` and `Dockerfile` use it to extract Discord emoji assets.

## Intentionally retained

- `worker_gateway.ts`, `wrangler.toml`, `.github/workflows/deploy-worker.yml`, `gateway_oauth.py` and the legacy D1 migration are retained. Earlier read-only audit records show legacy Cloudflare Workers and D1/KV bindings still exist. Before deleting these, verify deployed callback traffic, external consumers, stored OAuth credentials and a safe migration/revocation path. Do not destroy D1/KV resources as a repository cleanup shortcut.
- Historical root audit reports are explicitly marked superseded/historical; keep them for provenance rather than treating their old verdicts or test totals as current.
- DOCX asset catalogues and provider-icon references are retained until their contents and ownership are reviewed.

## Branch hygiene

The branch inventory contains many refs for merged PRs plus a small set of non-PR branches. Reviewed non-PR branches include three provider-intelligence snapshots and older guide-route, media-reset and writable-site-runtime fixes. The guide-route and writable-site-runtime changes are already superseded in `main`; the media-reset implementation is present in current `bot/media_cog.py` and `tests/test_mediareset_cleanup.py`. Provider-intelligence snapshots contain newer discovery metadata but remain informational/unverified and should be reviewed before integration. No unmerged branch is force-merged or discarded by this cleanup.

The connected GitHub actions available for this session do not expose a branch-ref deletion operation. Therefore merged branch refs are documented for pruning but are not falsely reported as deleted. Keep `main` as the only production branch.

## Remaining acceptance and retirement gates

- Verify the newest Wispbyte deployed SHA and success state using read-only deployment metadata.
- Verify real Discord `/imagine` and `/speak` attachments with owner-controlled credentials.
- Complete authenticated Discord OAuth and dashboard mutation/account-isolation journeys.
- Verify restart persistence and backup/restore using an isolated database copy.
- Review default-branch CodeQL alerts and run independent security analysis when available.
- Retire legacy Cloudflare Worker/D1/KV resources only after dependency, traffic and credential migration review with owner approval.
- Complete legal review of privacy/terms placeholders.

## Safety

PR #67 was merged at `b8e5648d70697d0ec405cbfddfd409547da8c34f`. Tests and Docker build passed on the PR head and the subsequent main push; CodeQL on the main push was still in progress at the last check. No manual production deployment/restart, credential mutation, database migration, database-path change, `MASTER_KEY` change or Cloudflare resource change was performed.

## Subsequent implementation work — 19 December 2026

PR #73 adds a service-aware provider catalog, Discord and dashboard discovery views, media provider search, provider-menu pagination, a native fal.ai FLUX Schnell image adapter, short-lived exact-input media test tickets, and a per-user cooldown for billable dashboard media tests. It also incorporates the dashboard API timeout fix and Docker login-action v4 update. These changes remain unmerged and are not production deployment evidence. PR #73 also supersedes the earlier 0.75 Great Sage speed setting with 0.65 and adds speech-text pause normalization; real listening acceptance is still pending.


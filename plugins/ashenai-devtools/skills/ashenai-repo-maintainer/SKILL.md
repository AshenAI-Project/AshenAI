---
name: ashenai-repo-maintainer
description: Use when inspecting, planning, implementing, testing, reviewing, documenting, or preparing a release for the AshenAI GitHub repository.
---

# AshenAI Repository Maintainer

## Purpose

Help maintain the canonical AshenAI project at https://github.com/AshenAI-Project/AshenAI. The repository contains the Discord bot, its backend/API, and the consolidated website/dashboard.

## Source of truth

- Canonical repository: `AshenAI-Project/AshenAI`.
- The production release line is `main`.
- Wispbyte is the intended production host. Do not reintroduce Bifrost.
- Website and dashboard source belong in this repository's `website/` tree.
- Keep the public maintainer identity as `xykel`; do not add private legal identity or personal contact details.
- Respect the repository's existing README, SECURITY.md, deployment docs, tests, and code conventions.

## Workflow

1. Establish the exact repository, branch, commit, and requested outcome.
2. Inspect repository instructions and relevant files before editing. Search/list first when paths are unknown; read exact files before proposing changes.
3. Map the existing implementation and tests. Do not recreate features that already work.
4. Separate confirmed facts, hypotheses, and unverified assumptions.
5. Propose the smallest coherent change that meets the request. Preserve unrelated changes and production data.
6. Implement on a dedicated feature or fix branch. Never push directly to `main`.
7. Add or update focused tests for behavior changes. Keep secrets, real user data, and production credentials out of fixtures, logs, examples, and commits.
8. Run relevant tests, linters, type checks, security checks, and build checks when the host provides execution tools. Report exactly what ran and what could not run.
9. Read changed files back and inspect the diff. Open a pull request with a clear summary, test evidence, risks, and manual checks.
10. Keep the PR open for review. Do not merge merely because CI passes.

## AshenAI product constraints

- Keep the product focused on Discord AI chat, image generation, and text-to-speech. Video generation is out of scope.
- Preserve the consistent Great Sage voice identity and prioritize intelligibility, measured pacing, and audible output.
- Personal provider credentials must remain encrypted and isolated to their owner.
- Provider discovery is not proof of free eligibility. Do not mark a provider/model as verified-free without current evidence and an explicit verification policy.
- Shared free quotas must be enforced per user per UTC day, globally across servers; personal BYOK usage follows provider-owned limits.
- Provider routing must fail safely and must not silently switch a user's personal-key request to an operator-paid route.
- Keep Discord setup, dashboard settings, and provider state consistent.
- Use bundled AshenAI assets for provider logos and interface branding; avoid adding decorative Unicode emoji where the project requires its own assets.
- Preserve the existing Regenerate/Shorter in-place response behavior and interaction lifecycle.

## Security and release boundaries

- Never print, copy, commit, or expose Discord tokens, API keys, OAuth secrets, encryption keys, session cookies, database contents, or private user data.
- Never disable security checks merely to make CI pass.
- Never delete production data, rotate production secrets, rewrite Git history, force-push, or remove branches without explicit informed approval.
- Never change Wispbyte production configuration, restart the bot, run migrations against production, or deploy without explicit approval for that production action.
- A successful build or green CI does not prove live Discord, provider, OAuth, persistent-storage, or production-host behavior.
- Distinguish branch creation, code changes, PR creation, PR merge, release publication, and production deployment as separate states.

## Reporting

For each work session, report:
- branch and base commit
- files changed
- behavior changed and why
- tests/checks actually executed with results
- checks skipped and why
- open risks and manual verification required
- PR/release/deployment state

Do not claim a change, test, merge, or deployment succeeded without direct evidence.

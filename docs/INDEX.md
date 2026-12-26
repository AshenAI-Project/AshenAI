# AshenAI documentation index

## Start here

- [Repository and system map](PROJECT_MAP.md) — product boundaries, code areas, user workflows, validation and operations.
- [End-to-end implementation roadmap](ASHENAI_END_TO_END_IMPLEMENTATION_ROADMAP.md) — phased plan, priorities, acceptance gates and architecture recommendations.
- [Provider billing verification](PROVIDER_BILLING_VERIFICATION_2026-12-18.md) — official current billing, Free Tier, trial and media API source checks.
- [Website design system](../website/DESIGN.md) — current brand tokens, typography, layout and accessibility polish backlog.
- [README](../README.md) — product overview, Discord commands and quick start.
- [Engineering changelog — 18 December 2026](ENGINEERING_CHANGELOG_2026-12-18.md) — provider recovery, Usage Insights, privacy and verification.

## AI providers and dashboard

- [Provider intelligence](PROVIDER_INTELLIGENCE.md) — provider health, credentials, model discovery, usage limits, quota signals and manual fallback.
- [Service-aware provider discovery](PROVIDER_SERVICE_DISCOVERY.md) — separate chat, image and Great Sage voice catalogs, connection states and safety rules.

## Current project status

- Active checklist: [\`tasks/plan.md\`](../tasks/plan.md)
- Architecture and delivery roadmap: [\`ASHENAI_END_TO_END_IMPLEMENTATION_ROADMAP.md\`](ASHENAI_END_TO_END_IMPLEMENTATION_ROADMAP.md)
- Repository cleanup audit: [\`REPOSITORY_CLEANUP_AUDIT_2026-12-19.md\`](REPOSITORY_CLEANUP_AUDIT_2026-12-19.md)

- [Per-model billing, consent and failover policy](AI_PROVIDER_FREE_TIER_AND_FAILOVER.md) — billing labels, exact-model authorization and routing constraints.
- [Dashboard Usage Insights](DASHBOARD_USAGE_INSIGHTS.md) — analytics data scope, retention, privacy and UI behavior.
- [Provider model/logo asset notes](provider-model-logo-assets.md) — source and usage notes for provider marks.

## Discord features
- [Discord moderation](MODERATION.md) — command permissions, role hierarchy, case lifecycle, audit history and privacy/retention release gates.
- [Discord Components V2 implementation guide](DISCORD_COMPONENTS_V2.md) — card layout rules, interaction privacy, editing constraints and regression tests.

- [Ash action provider matrix](ASH_ACTION_PROVIDER_MATRIX.md) — supported Ash reaction/media actions and provider mapping.

## Legal and privacy

- [Legal compliance readiness](LEGAL_COMPLIANCE_READINESS.md) — pseudonymous public operation, required operator disclosures, subprocessors, transfer safeguards, retention, rights and launch signoff checklist. This is not legal advice.

## Operations and hosting

- [Wispbyte MCP setup for OpenCode and other operator clients](WISPBYTE_MCP_SETUP.md)
- [SQLite backup and restore](DATABASE_BACKUP_RESTORE.md) — consistent WAL-aware backups, offline restore, integrity checks and website staging.
- [Single-host deployment](../SINGLE_HOST_DEPLOYMENT.md)
- [Deployment instructions](../DEPLOYMENT_INSTRUCTIONS.md)
- [Operational and security portal](ashenai-portal/README.md)
- [Portal architecture](ashenai-portal/docs/architecture.md)
- [Portal Discord guide](ashenai-portal/docs/discord.md)
- [Portal hosting guide](ashenai-portal/docs/hosting-wispbyte.md)
- [Portal operations](ashenai-portal/docs/operations.md)
- [Portal security guide](ashenai-portal/docs/security-flood.md)

## Security

- [Security policy](../SECURITY.md) — private vulnerability reporting, scope, safe testing and production-release boundaries.
- [Automated security workflows](../.github/workflows/codeql.yml) — scheduled CodeQL analysis for Python and TypeScript; Dependabot update policy is in [`.github/dependabot.yml`](../.github/dependabot.yml).

## Audits

- [End-to-end product and release review — 18 December 2026](END_TO_END_REVIEW_2026-12-18.md)
- [Live website audit — 18 December 2026](LIVE_WEBSITE_AUDIT_2026-12-18.md)
- [Earlier engineering changelog — 16 December 2026](ENGINEERING_CHANGELOG_2026-12-16.md)


## Dashboard and templates

- [Template Studio installation safety](TEMPLATE_INSTALLATION_SAFETY.md) — guild authorization, CSRF, preview/apply confirmation, partial-install recovery and rollback boundaries.


- [Provider credential lifecycle](PROVIDER_CREDENTIAL_LIFECYCLE.md) — encrypted multi-key storage, priority, disable/remove semantics, reset and per-provider limits.

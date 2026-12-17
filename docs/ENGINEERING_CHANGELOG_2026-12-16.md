# Engineering Changelog — Community Builder & Dashboard Expansion

**Work session:** 16 December 2026 (UTC)  
**Recorded:** 17 December 2026  
**Repository:** [resheeruu/AshenAI](https://github.com/resheeruu/AshenAI)  
**Branch:** `main`  
**Companion frontend repository:** [resheeruu/ashenai-website](https://github.com/resheeruu/ashenai-website)

> This document records the implementation completed during the 16 December work session, the verified repository checkpoints, and the remaining release work. A feature marked implemented means its source and automated coverage were added; it does **not** imply that the production Wispbyte process, Cloudflare Worker, Discord OAuth, or third-party provider has been live-verified.

---

## 1. Executive overview

The work session completed a substantial Community Builder and dashboard expansion across the AshenAI backend and its separate Cloudflare Pages frontend.

The main outcome is a unified dashboard direction with:
- A private template library and editable Template Studio.
- Safe Discord guild-template importing and installation.
- A community marketplace with owner approval and moderation.
- Template versions, remix attribution, creator notifications and engagement.
- My Servers controls for existing server settings and per-channel AI personas.
- Personal-provider-key-only dashboard AI, separated from the bot's optional global free route.
- A persistent dashboard-to-bot relay with tighter network exposure and path validation.
- Updated frontend pages, documentation, automated checks and Pages deployment.

The work deliberately did not restart or redeploy the live Wispbyte bot. Production OAuth/Worker configuration and real Discord account flows remain release gates.

## 2. Repository checkpoints

### Backend — AshenAI

- Latest recorded `main` commit after the work session: `3f0103ff5b4998bce77e42f5fd0359674a34c07c`
- Code/security checkpoint: `df2820f54d1ebbba1456b4c4bf071915f17fb678`
- Community Builder plan reconciliation: `65b22db01a066740e54d8724ad5e44d725a4f1d7`
- Final documentation checkpoint: `3f0103ff5b4998bce77e42f5fd0359674a34c07c`

### Frontend — ashenai-website

- Latest recorded `main` commit: `6f208aa177b43ea5c01c6e1b982a8f9182356794`
- Website checks: [GitHub Actions run 49846693028](https://github.com/resheeruu/ashenai-website/actions/runs/49846693028)
- Cloudflare Pages deployment workflow: [GitHub Actions run 49846692832](https://github.com/resheeruu/ashenai-website/actions/runs/49846692832)

### Backend verification checkpoints

- Tests workflow: [GitHub Actions run 49846644037](https://github.com/resheeruu/AshenAI/actions/runs/49846644037)
  - `typescript-tests`: passed.
  - `unit-tests`: passed.
- Docker build/push workflow: [GitHub Actions run 49846644167](https://github.com/resheeruu/AshenAI/actions/runs/49846644167)

The Docker workflow built and pushed an image. It did **not** restart the Wispbyte process or prove that the running bot is using that image.

## 3. Template Studio and safe installation

### Declarative template format

- Added a strict version-1 template schema and validator.
- Templates are declarative data, not executable code.
- Embedded provider credentials and executable fields are not accepted.
- Private template storage uses additive SQLite tables/indexes.
- Private template CRUD is authenticated; mutating routes use CSRF protection.

### Preview, apply and rollback

- Template preview is read-only and does not mutate a Discord server.
- The user must explicitly confirm before installation.
- Installation supports missing roles, categories, text channels and voice channels.
- Supported role permissions are allowlisted; elevated/unsafe permissions are stripped or rejected.
- Bot permissions are rechecked when the install is executed, not trusted only from an earlier preview.
- Each created Discord resource ID is recorded in the installation snapshot.
- Partial failures are recorded so rollback can be attempted.
- Rollback deletes only resources created by that installation; it must not delete pre-existing server resources.
- Supported AI settings are restored from the installation snapshot where applicable.

### Discord template import

- Added a public Discord guild-template import endpoint: `POST /api/v1/templates/import-discord`.
- Accepts a direct Discord template URL or code.
- Uses the documented Discord template API to obtain supported guild structure.
- Maps supported roles, categories and channels into the internal template representation.
- Removes elevated role permissions and reports unsupported channel types rather than pretending to reproduce them.
- Import adapters support Xenon and DiscordTemplates.me detail pages.
- The Xenon adapter resolves a public Discord template code.
- The DiscordTemplates.me adapter fetches only the fixed allowlisted host and extracts its official `discord.new` link.
- Arbitrary URL fetching, arbitrary host scraping and undocumented gallery APIs were intentionally avoided.

**Known boundary:** Marketplace discovery links users to Xenon and DiscordTemplates.me. Native indexing/search of those sites' entire gallery catalog is not implemented. Users select a template on the external gallery and import its individual detail page.

## 4. Community marketplace and publishing

### Submission and owner review

- Added a private community-submission queue.
- Submissions remain private until approved.
- Owner-only approve/reject workflow is enforced.
- The owner review UI is available at `dashboard/template-review.html`.
- `OWNER_ID` must be correctly configured for owner-only review operations.
- Editing a template invalidates its pending submission.
- Published templates are not edited in place; changes are represented through new versions/submissions.

### Version history

- Added persistent template version snapshots and changelog notes.
- Added version-history listing.
- Added restore-as-new-version behavior, preserving history rather than overwriting the past.
- Existing templates are seeded with their current version during migration.

### Engagement and moderation

- Persistent favorites.
- 1–5 star ratings.
- Editable written reviews.
- User report submission.
- Owner-only report dismissal and template hiding.
- Hiding a published listing does not delete the creator's underlying draft.

### Remix attribution and notifications

- Added `remixed_from` attribution.
- Studio clone/save flow preserves the original source template ID.
- Added persistent template notifications.
- The original creator receives an in-dashboard notification when their template is remixed.
- Added notification inbox endpoints and mark-read behavior.
- Marketplace inbox exposes creator notifications.

## 5. AI-assisted template editing

- Template Studio can request AI suggestions using the signed-in user's personal provider credentials.
- Dashboard AI does not silently use the Discord bot's global OpenRouter key.
- Suggestions identify changed top-level sections.
- The user can choose which changed sections to apply.
- Unselected sections remain untouched.
- Concurrent editor changes are preserved rather than blindly replaced.

**Current granularity:** Section approval is at the top-level template section. A nested field-by-field diff/merge interface is not implemented in this work session.

## 6. My Servers improvements

The My Servers UI was expanded to expose existing persisted server controls instead of inventing new configuration fields.

Available controls include:
- Response-channel restriction.
- Key Guard.
- Automatic thread behavior.
- QOTD scheduling/channel.
- Server AI provider and model policy.
- Fallback policy.
- Personality.
- System instructions.
- Lore/context.
- Per-channel AI personas.

### Per-channel personas

- Text channels can be listed for the selected guild.
- Users can add, edit and remove channel-specific persona instructions.
- Persona instructions are validated and bounded (maximum 50 entries; maximum 1,500 characters per prompt).
- Persona editing supports local live previews.
- Added five starter prompt presets:
  - Community guide.
  - Study helper.
  - Gaming companion.
  - Support triage.
  - Announcements assistant.
- Persona cards support editing and previewing the resulting instructions.

### QOTD validation fix

- QOTD channel validation now occurs before database mutation.
- Invalid channel input no longer partially updates server settings.
- The UI uses the scheduler's existing QOTD channel setting.
- No unsupported catch-up toggle was added.

## 7. Dashboard provider isolation and credential boundaries

The dashboard and Discord bot have deliberately separate provider boundaries.

### Dashboard

- Users configure their own provider credentials.
- Provider add/test/save/delete endpoints use encrypted AES-GCM vault storage.
- The dashboard Playground and template AI suggestions use the signed-in user's personal key.
- Dashboard inference uses direct provider APIs through the built-in AshenAI gateway.
- Dashboard requests do not fall back to the Discord bot's global free key or Discord runtime provider credentials.

### Discord runtime

- The optional global OpenRouter free route remains a Discord bot runtime feature.
- It is separate from dashboard BYOK.
- Personal provider credentials retain priority and isolation according to the bot's configured routing policy.
- Shared pooled provider access remains disabled pending provider-terms review and explicit owner approval.

## 8. Dashboard relay and backend hardening

The dashboard-to-bot connection work was consolidated around a persistent authenticated relay.

Changes recorded in the commit history include:
- Persistent WebSocket relay client.
- Dashboard API transport switched to the persistent relay.
- Relay lifecycle naming standardized.
- Dashboard API bound to loopback when the relay is enabled.
- Private loopback binding is forced whenever dashboard relay mode is enabled.
- Relay request-path validation tightened.
- Startup diagnostics improved.
- Protected relay credential reuse handled without exposing a new public listener.
- Compressed response bytes are preserved through the relay.
- Older marketplace query rows without remix metadata are handled safely.

The intended security boundary is that the dashboard-facing relay is authenticated and the internal dashboard API is not exposed as an unrestricted public listener when relay mode is active.

## 9. Frontend pages and routes

The authoritative frontend lives in the separate `ashenai-website` repository and is deployed through Cloudflare Pages.

Relevant pages:
- Dashboard: https://ashenai-website.pages.dev/dashboard/
- Template Marketplace: https://ashenai-website.pages.dev/dashboard/templates.html
- Template Studio: https://ashenai-website.pages.dev/dashboard/template-studio.html
- My Servers: https://ashenai-website.pages.dev/dashboard/my-servers.html
- Server Settings: https://ashenai-website.pages.dev/dashboard/server-settings.html
- Owner Template Review: https://ashenai-website.pages.dev/dashboard/template-review.html

Frontend work includes marketplace/Studio controls, template import, owner review, notifications, My Servers controls, per-channel persona editing/previews and prompt presets.

The Pages deployment workflow succeeded. A separate live browser inspection of all rendered pages and authenticated flows was not completed, so the deployment result must not be described as complete end-to-end acceptance.

## 10. Database and migration considerations

The Community Builder work adds persistent records for:
- Private templates and associated indexes.
- Template submissions/review state.
- Template versions and changelog notes.
- Installation snapshots and created-resource tracking.
- Favorites, ratings, reviews and reports.
- Remix source attribution.
- Creator notifications and read state.

These are additive schema changes. Production rollout still requires confirming that the actual runtime database is migrated and that the persistent host volume is intact. Do not assume a successful code test or image build applied production migrations.

## 11. Commit-level work trail

The following commit subjects are taken from the backend `main` history for the work session. This is a readable summary of the changes, not a replacement for the commit diffs.

| Commit | Change |
|---|---|
| `3f0103f` | Document unified dashboard capabilities and deployment boundary |
| `65b22db` | Reconcile completed Community Builder work and release gates |
| `df2820f` | Force private loopback binding whenever dashboard relay is enabled |
| `f58eedd` | Rename dashboard connection lifecycle to relay |
| `cb7fd01` | Bind dashboard API to loopback behind authenticated relay |
| `0f86ea5` | Cover template rows without remix metadata |
| `b99e8f1` | Preserve compressed response bytes through dashboard relay |
| `85a22ce` | Tighten relay path validation and startup diagnostics |
| `e25cc97` | Handle older template query rows in marketplace response |
| `5dc666c` | Fix marketplace engagement test fixture for remix attribution |
| `c83a25e` | Update marketplace fixture for remix metadata |
| `dd6fc7b` | Reuse existing protected relay credential |
| `a5d4236` | Test remix attribution and creator notifications |
| `dcb5fc0` | Expose creator notification inbox endpoints |
| `b56da86` | Track template remixes and notify original creators |
| `6db1a0b` | Add remix attribution and creator notifications storage |
| `fce1d39` | Switch dashboard API transport to persistent relay |
| `b0f6156` | Add persistent WebSocket dashboard relay client |
| `4b6964e` | Validate QOTD channel before mutating server settings |
| `4cb4486` | Test QOTD channel validation in My Servers |
| `0dc72cb` | Update My Servers feature completion status |
| `78eef04` | Expose safe QOTD channel control in My Servers |
| `4c8bd8f` | Mark template gallery detail import adapters complete |
| `8f59d25` | Test Xenon and DiscordTemplates gallery import adapters |
| `fff1b45` | Fix DiscordTemplates link extraction pattern |

The complete history remains available at:
https://github.com/resheeruu/AshenAI/commits/main

## 12. Remaining work and release gates

### A. Production host rollout

- [ ] Confirm Wispbyte is following the intended repository and `main` branch.
- [ ] Confirm the current production image/commit and deployment procedure.
- [ ] Confirm persistent SQLite volume and backup before migration.
- [ ] Apply any required additive database migration to the correct production database.
- [ ] Restart/redeploy the bot only in an approved maintenance window.
- [ ] Verify `/healthz`, `/readyz`, bot connection and command registration.
- [ ] Confirm runtime logs contain no secret values or authorization codes.

**Current status:** The Docker image build/push succeeded, but the Wispbyte runtime was not restarted by this work session.

### B. Cloudflare Worker and OAuth

- [ ] Verify Worker secrets exist and match the intended bot-side values:
  - `OAUTH_SECRET`
  - `MASTER_KEY_B64`
  - `GATEWAY_AUTH_SECRET`
- [ ] Verify the bot's `MASTER_KEY` and Worker `MASTER_KEY_B64` match exactly.
- [ ] Verify the bot's `GATEWAY_AUTH_SECRET` matches the Worker secret.
- [ ] Verify KV and D1 bindings target the correct Cloudflare resources.
- [ ] Verify the remote D1 migration using the authenticated `/admin/d1-check` endpoint.
- [ ] Run a test-account OpenRouter OAuth flow: start, callback, credential retrieval, chat use and remote deletion.
- [ ] Confirm failure handling does not claim remote deletion when it cannot be confirmed.

**Safety:** The OAuth Worker production workflow is manual-only. Do not deploy it merely because backend CI is green.

### C. Real Discord acceptance

- [ ] Test OAuth login and session lifecycle with an owner-controlled account.
- [ ] Verify manageable guild discovery.
- [ ] Verify per-request Discord permission revalidation.
- [ ] Test template preview without mutations.
- [ ] Test confirmed install, partial failure and rollback in a disposable test server.
- [ ] Test Xenon and DiscordTemplates.me imports with real public detail URLs.
- [ ] Test community submission, owner approval/rejection and publishing visibility.
- [ ] Test version creation/history/restore.
- [ ] Test favorites, ratings, reviews, reports and owner moderation.
- [ ] Test remix attribution and creator notification delivery.
- [ ] Test My Servers settings and persona changes against a test guild.
- [ ] Test personal provider add/test/save/delete and Playground isolation.

### D. Frontend acceptance

- [ ] Verify every dashboard page on desktop and mobile.
- [ ] Verify login, session expiry, CSRF handling and unauthorized states.
- [ ] Verify marketplace import and Studio editing end to end.
- [ ] Verify notification inbox and mark-read behavior.
- [ ] Verify all page links, external gallery links and legal pages on the production domain.
- [ ] Perform a real browser run after the backend runtime and Worker are configured.

### E. Documentation reconciliation

- [ ] Review the README's older “Backend API” section against the newer relay/dashboard implementation. Some existing README wording still describes the dashboard API as health/readiness-only and account endpoints as disabled; reconcile it with the current source before treating the README as the complete API contract.
- [ ] Keep `tasks/plan.md` as the live checklist and update its release gates only when each item is actually verified.
- [ ] Record the production deployed commit separately from the latest GitHub `main` commit.

## 13. Important architectural decisions to preserve

1. **No global-key leakage into dashboard AI.** Dashboard AI is personal BYOK; the optional global free route belongs to the Discord runtime only.
2. **No surprise server mutation.** Template preview is read-only; installation requires explicit confirmation and revalidation.
3. **Rollback is scoped.** Remove only resources created by the specific installation.
4. **Templates are data, not code.** Keep the schema declarative and reject executable fields and credentials.
5. **No arbitrary URL fetching.** Keep third-party import adapters host-allowlisted and based on official Discord template links.
6. **No undocumented gallery APIs.** Native gallery-index crawling remains out of scope unless a documented and safe interface is available.
7. **No unsafe permission grants.** Continue allowlisting supported Discord role permissions.
8. **No automatic Worker production deployment.** Keep the Worker workflow manual-only with D1 preflight and owner approval.
9. **No false production claims.** CI, Docker publication and Pages deployment do not prove live Discord/OAuth/provider acceptance.
10. **No LocalAI reintroduction as part of this dashboard work.** The current architecture does not require a bundled local model for dashboard AI.

## 14. Recommended implementation order

1. Reconcile README/API documentation with the current source and relay model.
2. Audit production environment variables and secret pairing without printing secret values.
3. Back up the Wispbyte SQLite volume and verify the production schema/migration state.
4. Verify Cloudflare KV/D1 bindings and D1 migration state.
5. Deploy/restart the backend in an approved window; verify health and readiness.
6. Complete Discord OAuth and personal-key-only provider tests with an owner-controlled test account.
7. Run template installation/rollback and marketplace moderation tests in a disposable Discord server.
8. Complete frontend desktop/mobile and authenticated browser acceptance.
9. Only then mark the dashboard release as production-accepted.
10. After acceptance, update this report and `tasks/plan.md` with the actual deployed commit, migration state and test evidence.

---

## 15. Final status

**Implemented in source and documented:** Community Builder template workflows, marketplace, versioning, moderation, remix notifications, My Servers improvements, persona previews/presets, personal-key dashboard boundary, and authenticated persistent relay hardening.

**Automated verification:** Backend test workflow and Docker image build/push succeeded; website checks and Pages deployment succeeded.

**Not yet proven live:** Wispbyte runtime rollout, production Cloudflare Worker configuration/migration, real Discord OAuth and permissions, provider requests, template operations against a real test guild, and full browser acceptance.

This report is an implementation record and release plan. It is not a declaration that every production integration has passed.

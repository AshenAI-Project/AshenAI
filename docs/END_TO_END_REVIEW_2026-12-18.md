# AshenAI end-to-end product and release review

> **Historical snapshot — 18 December 2026.** This review predates the native in-process gateway and Wispbyte-only consolidation. Bifrost is no longer an active runtime dependency; the old Bifrost-specific findings below are archived context, not current work. See [the current completion checklist](../tasks/plan.md) for verified status and remaining gates.


**Review date:** 18 December 2026  
**Repository:** `resheeruu/AshenAI`  
**Reviewed base:** `main` at `a88698ad17f37b7684b914573dce32aaed6972d3`  
**Working branch:** `upgrade/end-to-end-product-polish-2026-12-18`

## Scope

This review re-read the current repository tree, product architecture, provider policy, Discord command implementation, website and dashboard source, deployment notes, tests, open PR state, public website pages and Cloudflare Worker inventory. It is an implementation-oriented review, not a certification of production security or an authenticated end-to-end test.

## Product architecture confirmed

- AshenAI is a Discord bot with an authenticated dashboard and native in-process Python AI gateway.
- Provider requests use native adapters. The core path does not require LocalAI, LiteLLM or a Bifrost sidecar.
- Personal provider credentials are encrypted and user-scoped.
- Free is the default personal billing mode; Paid is explicit opt-in. Free mode must not silently route to a paid model.
- The operator-owned OpenRouter `openrouter/free` fallback is Discord-only and protected by persistent request/token limits and concurrency controls.
- Dashboard Playground and Template Studio inference must use only the signed-in user's saved credentials.
- The separate optional starter backend is controlled by `STARTER_ENABLED`, `STARTER_URL`, and `STARTER_KEY`; it is disabled by default and is not currently offered.
- Template Studio, Marketplace, server management, version history, approval-based AI suggestions and preview-first installation are implemented in source, but still require authenticated browser acceptance.

## Verified live website observations

Read-only Firecrawl checks on 18 December 2026 returned HTTP 200 for:

- `https://ashenai.freesrv.com/`
- `https://ashenai.freesrv.com/commands.html`
- `https://ashenai.freesrv.com/status.html`
- `https://ashenai.freesrv.com/guides/`
- `https://ashenai.freesrv.com/privacy.html`
- `https://ashenai.freesrv.com/dashboard/insights.html`

The live status page reported Discord connected/ready, the native gateway ready, website operational and dashboard API/bot ready at the time of capture. This is a point-in-time public health observation, not an uptime guarantee or proof of authenticated dashboard functionality.

### Critical public-copy discrepancy

The live and repository homepage described a daily shared starter allowance, sample remaining starter messages and a shared-capacity percentage. The current code defaults the separate starter backend to disabled. The actual operator-global OpenRouter fallback is a distinct Discord-only free route with request/token caps, not the same product as the starter backend.

The public privacy and terms pages also described the optional starter allowance in a way that could be read as currently available. This could mislead users about whether prompts are routed through their own provider or a shared service.

## Discord behavior defect found

The `StarterView` consent callback previously saved consent and replied “Starter enabled for you” without checking whether the backend was configured and enabled. The backend remained unavailable, but the UI falsely told users that it had been enabled. Its “Use my own key” action also jumped directly to OpenRouter rather than the general provider chooser.

The working branch now:
- Disables the starter-consent button when the backend is unavailable.
- Re-checks backend availability when the callback runs, so a stale view cannot save consent after configuration changes.
- Never records consent or claims success when the backend is off.
- Opens the general provider setup flow from the BYOK action.
- Clarifies `/starter`, `/mode` and the separate `/aimode` Free/Paid setting.

Regression tests were added for the disabled state, click-time guard and generic provider setup.

## Website and documentation changes in this branch

- Homepage hero and feature tour no longer promise a daily starter allowance.
- Homepage explains Free default, Paid opt-in, provider billing and the Discord-only shared fallback.
- FAQ clarifies how to avoid paid-model routing and what may be available without a personal key.
- Privacy notice separates personal BYOK, the operator-managed Discord fallback and the disabled starter backend.
- Terms page no longer presents the starter backend as an available product.
- Provider guide index explains Free/Paid and shared-route boundaries.
- Public command reference now includes `/aimode` and accurately describes `/starter` and `/mode`.
- README, provider policy documentation, implementation plan and documentation index are being aligned with the actual behavior.

## Cloudflare infrastructure observation

The Cloudflare read-only Worker diagrams confirmed that legacy Workers named `ashenai`, `ashenai-dashboard-api-proxy`, and `ashenai-oauth-gateway` remain deployed. The `ashenai` and `ashenai-oauth-gateway` Workers still have D1/KV bindings; the dashboard proxy has a Durable Object binding. Their existence does not prove that they are part of the current Wispbyte single-host request path. The current deployment docs say they are legacy/inactive for production traffic.

Cloudflare reported Workers Logs and Traces disabled for the inspected Workers. This is a monitoring gap to review before the next Worker release. No Cloudflare resources, secrets, databases or deployments were changed during this review.

## Bifrost self-service product gap

The current `main` architecture does not include an active Bifrost inference integration. Historical Bifrost branches contain an older shared-gateway design: AshenAI would own one Bifrost virtual key and send each user's provider key as a direct key. That is not the same as the requested public self-service experience where each user connects their own Bifrost endpoint and virtual key.

Do not restore the historical branch wholesale: it is hundreds of commits behind current `main`, and its Bifrost configuration includes an authentication-setting conflict that must be reconciled against the pinned Bifrost version. A user-owned Bifrost connection would also make the AshenAI server call user-supplied URLs, creating an SSRF boundary. A new implementation must validate HTTPS endpoints, reject private/link-local/loopback/metadata destinations, defend against DNS rebinding and redirects, enforce request timeouts/response-size limits, keep virtual keys encrypted and user-scoped, and preserve Free/Paid and provider-isolation policies. This is a separate security-reviewed feature, not a safe one-line provider addition.

## Open PR #43 reconciliation

PR #43 remains open and draft. Its current API metadata reports an older base SHA and a large historical changed-file count, while a direct compare of its head to current `main` reported 17 commits ahead, zero behind and only three effective changed files. This discrepancy must be reconciled by refreshing the PR base/diff before merging. Passing CI does not resolve this metadata discrepancy. No merge was performed.

## Release gates still outstanding

1. Run the current full Python, TypeScript, website and Docker checks on the upgrade branch.
2. Reconcile PR #43 base and diff metadata.
3. Complete an owner-controlled authenticated Discord OAuth journey.
4. Test personal provider add/test/save/delete, Free/Paid enforcement and fallback behavior with test credentials.
5. Test Template Studio AI suggestions, selective apply, marketplace publishing/review, My Servers permissions, preview/install and rollback in a test guild.
6. Verify image generation and Great Sage TTS delivery using configured provider credentials.
7. Verify restart persistence on the real Wispbyte volume and confirm the deployed commit SHA.
8. Decide whether legacy Workers should be retained or retired; do not delete them until all dependencies and credential migration paths are proven.
9. Review Worker observability and any configuration change against the current Wrangler/Cloudflare schema before deploying.
10. Re-scrape the production site after a merge/deployment. Source changes on this branch are not live changes.

## Safety boundaries

No production deploy, Wispbyte restart, Cloudflare mutation, secret read/write, D1/KV/DO deletion, branch deletion, PR merge or legal placeholder invention was performed. The production database and encryption key must remain untouched during website-only releases.


## Production website outage observed on 18 December 2026

A second, live read-only scrape contradicted the earlier point-in-time status observation: the homepage, `/status.html`, `/commands.html`, `/privacy.html`, and `/dashboard/insights.html` all returned the Wispbyte holding page titled **“Web server isn't running”**. The page explicitly says the subdomain is configured but nothing is listening on the configured public port `9002`.

This is a production availability incident, not a website HTML/CSS defect. The latest read-only checks did not reach AshenAI's actual website, dashboard or status handlers. Consequently:
- Mobile/desktop layout and accessibility checks could not be completed against the real website.
- The branch's website copy changes are not deployed and cannot be verified on the public site.
- The current hosting process or port binding needs inspection in the Wispbyte panel. Confirm the process is running and listening on `0.0.0.0:9002`, then re-check the root and status page.
- No Wispbyte panel connector/action was available in this session, so no restart or server-side mutation was attempted. Do not assume the Discord bot process is also offline; this observation only proves the website listener is unavailable through the public subdomain.

This live outage supersedes the earlier point-in-time status-page observation above.


## Follow-up live verification — 18 December 2026

A later fresh fetch confirms the public root and `/status.html` are serving AshenAI again rather than the Wispbyte holding page. The status page currently reports Discord bot connected/ready, native AI gateway ready, website operational, and dashboard API/bot ready. The prior listener outage appears recovered at the HTTP/application level.

The website content is still stale relative to this upgrade branch: the live homepage continues to advertise a daily starter allowance, and the live Terms page still describes an optional shared starter allowance. The branch's corrected homepage/privacy/terms/guide copy has not been deployed. The public dashboard insights page loads its sign-in preview, but authenticated dashboard journeys remain untested.

This follow-up supersedes the earlier statement that the public listener is currently offline. Do not close the release gate until the operator confirms Wispbyte console/startup state and the actual deployment commit. A successful HTTP response is not evidence of restart persistence, resource health or deployment parity.


## Follow-up audit — provider branding and Bifrost UI accuracy

A second source-level pass checked the dashboard provider picker against the exact pinned @lobehub/icons-static-svg@1.107.0 package metadata rather than guessing logo filenames.

- Added the verified chutes.svg and zai.svg marks to the shared dashboard registry.
- Kept siliconflow and llm7 on the explicit text-label fallback because the pinned package contains no exact matching provider mark. In particular, the similarly named SiliconCloud asset is not silently reused for SiliconFlow.
- Kept Deepgram out of the Mono registry; the active Great Sage voice integration uses its separately documented official Deepgram icon and brand image.
- Added regression checks for these mappings and intentional fallbacks.
- Corrected the dashboard provider setup notice: AshenAI's current dashboard uses its native in-process provider adapters and personal credentials. User-owned Bifrost virtual-key integration is not available in this build. The product request remains a separate planned feature with SSRF/DNS-rebinding and per-user secret-isolation requirements.

These are source and documentation changes on the working branch only. They do not update the live Wispbyte website or production bot.


## Follow-up reconciliation — 2026-12-18

This addendum supersedes the earlier open-PR statements above where they conflict; the original observations remain a historical record of the earlier scrape.

- PRs #43, #44, and #45 are now merged into `main`; there are no open PRs or issues at the time of the follow-up repository audit.
- A later read-only live-site check returned HTTP 200 for the homepage, status page, dashboard Insights page, and dashboard Providers page. Insights now renders its analytics interface rather than the retired placeholder.
- The exact commit running on Wispbyte was not independently confirmed. Public HTTP success and a ready status page are not proof of the deployed Git SHA.
- No production restart, database mutation, key rotation, or deployment was performed during the follow-up audit.


## Full repository re-audit addendum — 18 December 2026

This addendum supersedes earlier point-in-time branch and PR statements above where they differ.

- The canonical repository was re-read from its current GitHub tree. The baseline inventory contained 471 tracked files across bot/assets, website/dashboard, core, tests, documentation and configuration.
- PRs #43, #44 and #45 are merged. PR #46 remains open and unmerged; it contains the privacy lifecycle, shared media quota/revocation, Paid-mode search, provider discovery, startup dependency mapping and documentation fixes.
- The earlier PR #46 revision passed 671 Python tests plus Worker TypeScript/typecheck, dashboard JavaScript syntax and Docker build checks. Follow-up changes were then added: SQLite-backed privacy deletion coverage, anonymized template/character tombstones, guild-route cleanup, complete media credential reset, discovery metadata escaping, signed-out dashboard provider UX and public privacy/status copy. These later changes must pass fresh exact-head CI before release.
- The provider discovery snapshot is refreshed every six hours. The Discord setup action displays the current cached snapshot; it does not synchronously scrape providers. Discovery remains non-routable and does not imply Free eligibility.
- A fresh public-site sample returned HTTP 200 for the homepage, commands, privacy, terms, status, dashboard overview, Insights, Marketplace and Template Studio. Signed-in OAuth, dashboard mutations, live provider delivery and real Discord command acceptance remain unverified.
- The Providers dashboard's signed-out state exposed a misleading discovery error. A source fix now separates public discovery metadata from personalized model selection and displays an explicit Discord sign-in requirement.
- The status page reports bot/gateway/dashboard readiness only; it does not actively probe image generation or Great Sage TTS. The public copy now says so.
- Wispbyte MCP access is currently blocked because the account AI pass expired. The latest deployed SHA cannot be verified. Do not treat an earlier deployment record or public HTTP 200 as proof of the current runtime.
- No merge, production database migration, database path change, MASTER_KEY change, Wispbyte restart or Cloudflare Worker deployment is authorized by this audit. The exact PR head and CI must be rechecked before any release.


## Provider and media source verification — 18 December 2026

- Cloudflare's official model page confirms the FLUX.1 Schnell ID and base64 image response shape. Workers AI has a 10,000-Neuron daily no-charge allocation; Workers Free fails after it, while Workers Paid bills overage. AshenAI cannot inspect the account plan or shared account usage.
- Deepgram's current Flux TTS voice catalog confirms flux-cliff-en is Cliff, American, male. Flux TTS uses /v2/speak; speed 0.65 is within the documented 0.5–1.5 range and expressivity 0 is the tuned default. The implementation now normalizes whitespace and adds sentence pauses before synthesis; final pacing still requires listening acceptance on real Discord audio.
- Mistral Free mode has no API usage; Cerebras' $5 Free Trial is time-limited and requires a verified payment method; Zhipu's current pricing does not establish CogView as permanently free. The Free-model policy and public guides are aligned with these distinctions.
- OpenRouter free-model limits are account-dependent and exposed in key metadata. The old public guide's hard-coded model examples were replaced with the dynamic openrouter/free route and official Free Models collection.
- The unused legacy Cloudflare Aura/Zeus voice helper was removed. Deepgram Flux Cliff remains the only active Great Sage voice.


## Media URL security follow-up — 18 December 2026

The provider image download path was tightened after source review found that Zhipu and AI Horde returned image URLs that were fetched without consistent destination validation. The new helper requires HTTPS, rejects userinfo/nonstandard ports/private IPs, resolves DNS and rejects non-public addresses, enforces a proper BigModel domain boundary for Zhipu, and validates every redirect without automatic redirect following. Regression tests cover private IP literals, lookalike domains, private DNS results and redirect targets. This remains pending exact-head CI.


### Zhipu source correction

A second lookup in the current docs.bigmodel.cn documentation confirms CogView-3-Flash is a free image model. Its current API schema accepts cogview-3-flash and returns data[0].url. The earlier finding based on the older open.bigmodel.cn site was incomplete and is superseded. The current provider billing document links the new official model overview, pricing page and image API reference.
## Latest continuation update — 18 December 2026

This section supersedes earlier branch/PR and live-provider-UI statements where they conflict.

- Active remediation PR is #46, branch `fix/full-audit-auto-provider-discovery`, retargeted to current `main` at `61e77e62e4266f1cffcd96cee95cbd82d198f585`. It remains open and unmerged. Duplicate PR #47 was closed as superseded.
- Latest code-bearing commit `1641fbc00b847a8ca4695e55827719b833b5ab63` passed 701 Python tests, Worker TypeScript tests/typecheck and the single-host Docker image build. Later commits refreshed docs and public privacy copy; check the current PR head's latest CI before release.
- A second privacy review found the original template JSON could remain inside guild installation rollback snapshots after `/deletedata`. The PR now scrubs those snapshots, makes removed template tombstones private, and defers the long-running deletion interaction. The privacy notice now explains marketplace removal, snapshot scrubbing and anonymized community references.
- Live Firecrawl verification confirms homepage, Insights, Providers and privacy pages return HTTP 200. The public provider catalog API returns HTTP 200 and reports 27 providers / 81 model records with explicit discovery-only policy and no automatic Free enrollment.
- The live Providers page's signed-out discovery error is confirmed in the deployed JS: it batches the public catalog and two authenticated personalization endpoints in one `Promise.all`, so an expected 401 hides the public catalog. PR #46 separates public metadata loading from personalized data and handles 401 as a sign-in notice. This client fix is not live until an approved release.
- The public homepage now states that Free mode is the default and provider billing remains the user's responsibility; it does not advertise a daily starter allowance. The earlier daily-starter copy observation is historical and superseded by the latest scrape.
- Wispbyte MCP's free-server AI pass is expired. Live deployed SHA, server runtime health and restart persistence remain unverified. Do not deploy, merge, restart or mutate production data without explicit release approval.
- Graphify's repository index is behind the current PR head and its monthly PR-review allowance is exhausted (10/10 until 1 January UTC); its impact results are treated as stale architecture hints, not current-branch validation.
## Latest operational and CI recheck — 18 December 2026, 16:55 Asia/Manila

- Wispbyte MCP access is active. Read-only deploy history confirms the production host is running `main` at `61e77e6`. The test-only push to that commit did trigger the configured automatic pull/restart; the deploy completed successfully. This corrects the earlier statement that the deployed SHA/restart state was unknown.
- The Wispbyte status endpoint reports the process running, with approximately 56.6 MB RAM used of 512 MB and 556.6 MB disk used of 1 GB. CPU was idle at the time of inspection. No console output or internal address was used in this verification.
- Environment variable inventory confirms 33 variables are present, including the image and Deepgram voice credentials. Values remain hidden. Presence is not proof that provider keys are valid, funded, permitted or that Discord attachments work.
- PR #46 remains open and unmerged, head `2aa210c36ed84222901057f6852c3c81e5028269`, base `main` `61e77e62e4266f1cffcd96cee95cbd82d198f585`. Python (702 tests) and TypeScript Worker checks passed at that head; the Docker PR build was still in progress at this snapshot.
- A workflow gap was found in scheduled provider-intelligence PRs: GitHub suppresses automatic `pull_request` workflows for PRs created with `GITHUB_TOKEN`. The refresh workflow now explicitly dispatches the safe `tests.yml` workflow against its generated branch and intentionally does not dispatch the Docker image-publishing workflow.
- GitHub's Cloudflare integration created a Worker PR preview for the feature branch; it is not the production Worker. No manual Worker deployment was run. Vercel's automated preview attempt was skipped due to the account's daily deployment limit; no Vercel production deployment was performed.
- Daybreak Security access returned `access=denied`, with no GitHub connector IDs, so no Daybreak scan could be launched. Treat manual source review and CI as the only current security evidence; do not call this a clean security scan.
- No PR merge, intentional Wispbyte deployment/restart, production DB mutation, database-path change, MASTER_KEY change, manual Worker deployment, or legacy cleanup was performed during this continuation.
## CodeQL remediation verification — 18 December 2026

- The first CodeQL scan identified one high-severity `js/user-controlled-bypass` finding at the Providers dashboard's automatic OpenRouter OAuth start. A URL query parameter could initiate provider authorization without an explicit click.
- The dashboard now uses URL/session intent only to preselect OpenRouter and show a prompt; provider authorization starts only after the user clicks the button. A regression test enforces this.
- Fresh CodeQL v4 scan on head `1b56d953d4e6f155de55806a2cbe7cb247068d50` completed successfully and reports **no new alerts in code changed by this pull request**. This is not a claim that the repository has zero pre-existing alerts.
- Exact-head Python suite: 704 tests passed; TypeScript tests passed; single-host Docker PR build passed; Cloudflare Worker preview build passed. The Cloudflare result is a PR preview only, not a production Worker deployment.
- Daybreak Security remains inaccessible (`access=denied`), and Graphify's monthly PR-review limit is exhausted. These tools did not provide an additional review.
## Final continuation checkpoint — 18 December 2026

- Current PR #46 head at this checkpoint: `4e50e0300ad32ae972ec7cb10adcf85015bf3e49`; base `main` remains `61e77e62e4266f1cffcd96cee95cbd82d198f585`. PR remains open, mergeable and unmerged.
- Exact-head checks: 705 Python tests passed, TypeScript Worker checks passed, single-host Docker PR build passed, CodeQL v4 passed with no new alerts in code changed by this PR, and the Cloudflare Worker PR preview build passed.
- The first CodeQL run's high-severity URL-driven OAuth initiation finding was fixed; authorization now requires an explicit button click. The regression test passes.
- Provider-intelligence CI dispatch now uses repository_dispatch with a branch payload, so the refresh workflow no longer needs actions:write. Both test jobs check out the exact payload branch.
- Added weekly Dependabot groups, CodeQL schedule, SECURITY.md and docs index links.
- Wispbyte read-only status still confirms production is running main `61e77e6`; no additional production deployment/restart occurred during this continuation. Required image/Deepgram environment variables are present, but real provider generation/audio playback remains untested.
- Graphify review is unavailable until 1 January UTC due monthly free limit; Daybreak Security returned access denied. CodeQL is the only completed automated static security scan in this continuation.
- The PR has 201 incremental commits; a squash merge is recommended after explicit owner approval to keep main's history clean. No merge or production release is authorized by this audit.
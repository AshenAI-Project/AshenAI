# AshenAI repository and system map

This document is the maintained orientation guide for contributors. It describes the repository as implemented, not a promise that every optional integration is configured or deployed.

## Product boundaries

AshenAI is a Discord bot with an authenticated web dashboard and a native, in-process AI gateway. Provider requests go directly from the AshenAI process to provider APIs. The project does not require a LiteLLM or Bifrost sidecar for its core inference path.

- Discord inference follows the bot's configured per-user and explicitly enabled shared-route policy.
- The operator's optional global OpenRouter free route is for Discord bot traffic only.
- Dashboard Playground and Template Studio inference use the signed-in user's own saved provider credentials.
- Models are labelled individually as FREE, CONDITIONAL FREE, PAID or UNVERIFIED. Paid and unverified models require exact-model consent; Conditional Free requires account-tier attestation.
- Provider alternatives are recommendations only. Credential, model, provider, and billing-mode changes require user action.
- LocalAI is not part of the intended production architecture.
- No deployment is performed by repository-only changes.

## Main code areas

| Area | Responsibility |
|---|---|
| `main.py` | Process entry point, dependency checks, bot startup and extension loading |
| `bot/` | Discord commands, chat flow, setup UX, community features, memory center, privacy, reminder scheduler, media and dashboard HTTP handlers |
| `core/` | Provider adapters and gateway, model policy/catalog, encrypted credentials, database, limits, templates, history and runtime services |
| `website/` | Public website, guides, dashboard pages, styles, scripts, branding and static assets |
| `worker_gateway.ts` | Retained legacy Cloudflare OAuth Worker source; not part of the Wispbyte runtime. Keep until the deployed Worker and its D1/KV data are formally retired. |
| `gateway_oauth.py` | Older standalone OAuth implementation. The current same-host OpenRouter OAuth routes are in `bot/openrouter_oauth.py` and are registered by `bot/api.py`; this file is not the Wispbyte runtime entry point. |
| `tests/` | Offline Python unit/regression tests and Worker test coverage |
| `.github/workflows/` | Automated validation and container build workflows |
| `docs/` and root Markdown files | Architecture, deployment, security, operations, provider policy and change records |

## Important user-facing workflows

### Discord provider setup and chat

1. The user configures a provider through the private Discord setup flow.
2. Credentials are encrypted before persistence.
3. The gateway uses direct provider adapters and the active model/billing policy.
4. Per-credential circuit state avoids repeatedly retrying a key during cooldown.
5. Recovery is detected by a subsequent successful request; success resets consecutive failures and cooldown.
6. Failover is limited by policy and by whether output has started, preventing mixed or duplicated streamed responses.
7. The operator-owned OpenRouter route is Discord-only and permanently free-only. It has persistent owner-set daily request/token caps, an atomic request reservation, and a separate concurrency gate.
8. Route-source attribution distinguishes operator-global free traffic from personal OpenRouter OAuth/BYOK and other BYOK credentials. Only operator-global usage consumes the shared caps. Each shared request reserves an estimated input budget and receives an output-token ceiling; final provider usage settles the reservation. Tokenizer-estimation variance can still cause a small overrun.
9. The shared-route guard is applied to chat, character replies, /ask Options model comparison, /quiz, code-helper completions and the final global fallback.
10. Discord users can add up to five encrypted credentials per provider and use `/settings keys` to promote a primary key or remove retired keys without exposing secret material.

### Dashboard BYOK

1. Discord OAuth establishes a dashboard session.
2. Mutating API calls require the session's CSRF token.
3. Provider credentials are isolated by signed-in Discord user and stored encrypted.
4. The dashboard uses the user's saved credentials for inference and does not use the operator's Discord-only global key.
5. Provider health, quota and attempt-history views are observational. Refreshing these views does not call the provider.
6. Dashboard fallback recommendations are advisory; live chat failover uses only per-user authorized provider/model routes.

### Dashboard analytics

The authenticated `GET /api/v1/dashboard/provider-usage` endpoint returns daily aggregates for dashboard Playground and Template Studio inference. Usage Insights displays current-month totals and up to 30 days of daily rows. Token counts are provider-reported only. No currency cost is estimated. Discord traffic, connection tests, model discovery and unrelated inference are excluded. See [Dashboard Usage Insights](DASHBOARD_USAGE_INSIGHTS.md).



### Provider branding

The shared provider registry lives in core/provider_branding.py. Dashboard AI provider/model icons use the pinned LobeHub Mono asset registry in website/dashboard/provider-icons.js. The fixed Deepgram Great Sage Voice flow is separate: it uses Deepgram's current official PNG icon and official homepage brand image in the Discord setup card and /speak response. See docs/provider-model-logo-assets.md.

### Discord Components V2 UX

Personal command flows use LayoutView cards built from Container, TextDisplay, and ActionRow components. Current V2 migrations include /status, /model, /leaderboard, /budget, /privacy, /memory, and /server guided setup.

The message remains Components V2 after it is first sent. Cancellation, timeout, and completion states must remain V2; do not attempt to edit a V2 message back to legacy content or embed fields. Personal settings and credential actions remain ephemeral, and interactive views must enforce their owner/permission checks on callbacks. Global Discord route details are owner-only. See [Discord Components V2 implementation guide](DISCORD_COMPONENTS_V2.md).

## Website structure

- `website/index.html` and the public command, status, privacy, terms and guide pages form the public site.
- `website/dashboard/` contains authenticated dashboard screens, shared API/auth behavior, shared navigation, provider configuration, template workflows and analytics.
- `website/dashboard/shared-shell.js` owns the common dashboard sidebar and navigation links.
- `website/dashboard/api.js` owns the shared dashboard API client and signed-in/preview gate.
- `website/site-shell.css` and `website/site-shell.js` provide the public-site shell.
- `website/scripts/check_site.py` validates local HTML/CSS asset references and prevents references escaping the website root. It also validates sitemap URL targets and the crawler policy.
- `website/sitemap.xml` lists public pages only; `website/robots.txt` excludes authenticated dashboard routes from crawling.
- `website/brand/` and related asset directories contain project-owned visual assets. Provider marks must not be represented as official logos unless the source and usage rights are verified.

## Validation

Run the same offline checks used by CI from the repository root:

```bash
python website/scripts/check_site.py
python -m unittest discover -s tests -v
npm ci
npm run typecheck
npm test
find website/dashboard -name '*.js' -print0 | xargs -0 -n1 node --check
```

The CI workflow also validates bundled Discord assets and runs the static website reference checker. These checks do not validate live provider billing, Discord OAuth production configuration, or deployment health.

## Operational constraints

- Keep the runtime small: the single-host deployment is designed for constrained hosting.
- Do not add mandatory provider sidecars or heavyweight model runtimes without a demonstrated need and explicit approval.
- Never log or return API keys, authorization headers, raw credential material, prompts, or private responses from provider diagnostics.
- Public `/healthz` and `/readyz` responses expose only service and readiness booleans. Provider-level request counters, latency, status, cooldowns and tracked-credential counts are internal diagnostics and must not be returned from unauthenticated health endpoints.
- Do not infer quota or billing from missing provider headers.
- Do not label dashboard-only usage as total bot usage.
- Do not claim a successful deployment from a passing build; deployment is a separate operation.

## Documentation index

- [Provider intelligence, credential health, quota signals and usage limits](PROVIDER_INTELLIGENCE.md)
- [Dashboard Usage Insights scope and UI](DASHBOARD_USAGE_INSIGHTS.md)
- [Per-model billing, consent and failover policy](AI_PROVIDER_FREE_TIER_AND_FAILOVER.md)
- [Single-host deployment guide](../SINGLE_HOST_DEPLOYMENT.md)
- [Deployment instructions](../DEPLOYMENT_INSTRUCTIONS.md)
- [Discord and operational portal](ashenai-portal/README.md)

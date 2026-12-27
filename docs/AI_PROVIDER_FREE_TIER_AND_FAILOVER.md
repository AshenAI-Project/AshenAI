# AshenAI AI Gateway: Per-Model Billing, Consent and Failover

Updated: 2026-12-26

## Product rules

1. **Every provider/settings model has its own billing label.** AshenAI uses FREE, CONDITIONAL FREE, PAID and UNVERIFIED; providers with mixed model billing are shown as MIXED.
2. **FREE is evidence-based.** Only reviewed no-charge model routes are eligible automatically, subject to provider limits and account conditions.
3. **CONDITIONAL FREE requires account-tier attestation.** Groq and SambaNova require users to confirm that their account is still on the eligible Free tier. A user on a billable tier may instead authorize that exact model as paid.
4. **PAID and UNVERIFIED require exact consent.** A user must approve the exact provider/settings model before its key is tested, saved or used. Image and Voice provider consent are separate and scoped by service.
5. **No silent paid fallback.** When an authorized route is exhausted, failover may use another connected model only if that exact model is also eligible or already consented. Unknown or unapproved models are skipped.
6. **Fail over only to the user's configured providers.** The gateway tries eligible credentials and models in the user's provider priority order. Same-provider key rotation and cross-provider fallback happen only before the first output token.
7. **No mid-stream provider switching.** If a response has already emitted a token, AshenAI stops rather than mixing two partial answers.
8. **Credential isolation.** Discord and Dashboard requests use the signed-in user's saved key(s) for personal BYOK. The operator's global OpenRouter key remains a Discord-only owner fallback; dashboard inference must never use it.
9. **No default external gateway dependency.** AshenAI's native in-process Python gateway remains the control plane. Bifrost and LiteLLM are not mandatory runtime sidecars; this keeps the bot compatible with the constrained Wispbyte host.

## Shared Discord free route vs optional starter backend

These are separate systems and must not be described as one daily starter allowance:

- **Operator-global OpenRouter fallback:** a Discord-only route using the operator's OpenRouter key and the fixed `openrouter/free` model. It is subject to persistent daily request/token caps and a concurrency gate. It may be unavailable after its limits are reached. It is not used by dashboard inference.
- **Optional starter backend:** a separate OpenAI-compatible backend controlled by `STARTER_ENABLED`, `STARTER_URL`, and `STARTER_KEY`. It is disabled by default and is not currently offered. Do not present it as an available free trial unless the owner explicitly configures it, confirms provider terms, and enables it.
- **Personal BYOK:** uses the requesting user's own provider credentials. Dashboard inference is personal-key-only.

The `/settings starter` command reports whether the optional starter backend is available. `/settings panel` opens AI chat provider selection; `/settings panel` summarizes saved AI, image, and Great Sage voice connections. Per-model billing labels and consent do not enable the starter backend or alter the operator-global route.

## User experience

### Discord

- `/settings panel` opens the private connections hub for AI Chat, Image Generation and Great Sage Voice. Each category shows **Already set up** with the number of saved providers, or **Not set up** when no connection is saved. Every provider choice is marked **Already set up** when a saved connection exists or **Not set up** when it does not. This is a saved-configuration indicator, not a live provider health check; use the provider test to confirm current access. It never displays API keys.
- `/settings panel` opens directly to AI Chat Providers and shows the same per-provider saved-connection indicators for that category.
- Provider/settings model discovery is automatic and does not require a Search providers or View discovered providers action in Discord setup. `/settings panel` lists only connectable AI chat integrations; `/settings panel` lists connectable AI, image, and voice integrations; the Dashboard remains the place to browse the full discovery catalog and model metadata.
- `/settings panel` → AI Chat Providers: connect a chat provider and choose a model. Every model option displays its billing label.
- FREE models are eligible under their reviewed conditions. CONDITIONAL FREE requires typing `FREE` only when the provider dashboard confirms the eligible tier.
- PAID and UNVERIFIED models require typing `I AGREE` to authorize charges for that exact provider/settings model before the connection test. A newly supplied consent grant is persisted only after the provider test and encrypted credential save succeed; failed setup does not leave a new authorization behind.
- `/consent` privately lists paid-model, paid-media and conditional-Free authorizations. Users can revoke an individual record; revocation affects future AshenAI requests and does not reverse charges already incurred with the provider.
- A CONDITIONAL FREE model can be used as paid when the user types `I AGREE` instead of attesting to the Free tier.
- `/settings model` can select only a model already eligible or explicitly authorized. To grant consent for another chat model, use `/settings panel`.
- Provider-priority selection and automatic failover include only providers with at least one model already authorized for the user. Within each provider, fallback models are ranked for coding, reasoning or long-context prompts without changing billing eligibility.
- Model capability metadata is read conservatively from the discovery snapshot. Vision/audio/video/context support is used only when explicitly described for that exact model; tool-calling and structured-output support remain unknown unless a source supplies those fields. A requested capability that is unknown is not considered supported for automatic fallback.
- The global `/aimode` command has been removed.

### Website Dashboard

- Dashboard → My AI Providers displays FREE, CONDITIONAL FREE, PAID and UNVERIFIED labels at model level and a derived provider-level summary (including MIXED).
- Selecting or saving a PAID / UNVERIFIED model triggers a separate exact-model consent prompt. The backend rechecks consent when testing, saving and running inference.
- CONDITIONAL FREE models require either an account-tier attestation or exact paid-model consent.
- Image and Great Sage Voice provider consent is separate and scoped by user, service and provider.
- Personal image generation may fail over to another provider only when the user has that provider's own key and has authorized that exact media provider. Only definitive 401, 402, 403 and 429 rejections permit cross-provider retry; timeouts and 5xx responses stop to avoid duplicate billable jobs. Shared operator credentials are never a fallback target for a personal-key request.
- Great Sage Voice remains one fixed Deepgram Flux Cliff voice. It may rotate the user's saved Deepgram keys after a definitive credential/quota rejection, but it never switches to a different voice provider or identity.
- Playground, Template Studio and saved-key tests use only the authenticated user's own saved credentials and authorized models.
- Dashboard fallback recommendations are advisory. Live Discord routing can fail over automatically only to routes already eligible or authorized for that user.
- The dashboard never reads or falls back to the operator's global Discord OpenRouter key.
- The global billing-mode selector and its API endpoints have been removed.

## Provider support in the current native gateway

Provider IDs are grounded in `core/gateway.py` and `core/settings models.py`. The native gateway currently supports 21 provider IDs: OpenAI, Anthropic, OpenRouter, Groq, Google Gemini, DeepSeek, Mistral, Together AI, Cerebras, Cohere, Cloudflare Workers AI, xAI, Fireworks AI, DeepInfra, SambaNova, NVIDIA NIM, Hugging Face Inference Providers, Chutes, SiliconFlow, Z.ai, and LLM7. Availability, model IDs, quota, and pricing can change; a valid API key does not guarantee a free allowance.

| Provider | Native adapter | Billing labels / eligible models | Notes |
|---|---:|---:|---|
| OpenRouter | Yes | `openrouter/free` and explicit `:free` variants only | Dynamic free router preferred. Explicit `:free` model variants have $0 inference pricing; request caps depend on provider/settings model and credits purchased. A negative account credit balance can still return HTTP 402. Do not hard-code one daily limit. |
| Groq | Yes | Conditional Free: `openai/gpt-oss-120b`, `openai/gpt-oss-20b`, `qwen/qwen3.8-27b` | User must confirm the Groq Free plan is active and Developer tier is not enabled. AshenAI stores a per-user attestation and blocks the route until confirmed. Developer tier requires a valid payment method and bills token usage. |
| Google Gemini | Yes | PAID / UNVERIFIED; exact-model consent required | Free eligibility and billing tier are project/account-specific; API keys inherit the project's billing status. AshenAI cannot inspect it. |
| Cloudflare Workers AI | Yes | None — PAID / UNVERIFIED; exact consent required | Cloudflare provides 10,000 Neurons/day at no charge. Workers Free fails requests after the allocation; Workers Paid bills overage at $0.011/1,000 Neurons. AshenAI cannot detect account plan from the API key, so Cloudflare chat is not in the verified FREE catalogue. Credential format is `ACCOUNT_ID|API_TOKEN`. |
| SambaNova | Yes | Conditional Free: `gpt-oss-120b`, `gemma-4-31B-it` | User must confirm no payment method is linked. AshenAI stores a per-user attestation and blocks the route until confirmed. Hosted models are Preview/evaluation only. |
| Cohere | Yes | None currently | Trial and production key types are not reliably distinguished by AshenAI. UNVERIFIED until trial eligibility can be verified; exact-model consent required. |
| OpenAI | Yes | None | PAID; exact-model consent required. |
| Anthropic | Yes | None | Paid API usage; PAID / UNVERIFIED; exact-model consent required. |
| DeepSeek | Yes | None | Paid API usage; PAID / UNVERIFIED; exact-model consent required unless a no-charge API model is reviewed and added. |
| Mistral | Yes | None | Do not label API usage as permanently free; PAID / UNVERIFIED. |
| Together AI | Yes | None | Paid API usage; PAID / UNVERIFIED. |
| Cerebras | Yes | None | Do not treat temporary credits as a permanent free tier; PAID / UNVERIFIED in the current catalogue. |
| xAI | Yes | None | Grok API through OpenAI-compatible chat endpoint; PAID / UNVERIFIED. |
| Fireworks AI | Yes | None | OpenAI-compatible hosted model inference; PAID / UNVERIFIED. |
| DeepInfra | Yes | None | OpenAI-compatible API at `/v1/openai`; PAID / UNVERIFIED. |
| NVIDIA NIM | Yes | None | OpenAI-compatible hosted NIM endpoint; PAID / UNVERIFIED. |
| Hugging Face Inference Providers | Yes | None | Router supports OpenAI-compatible chat completions; provider billing applies; PAID / UNVERIFIED. |
| Chutes | Yes | None currently | OpenAI-compatible adapter is available; no model is in the verified Free allow-list. Check account terms and pricing. |
| SiliconFlow | Yes | None currently | OpenAI-compatible adapter is available; no model is in the verified Free allow-list. Check account terms and pricing. |
| Z.ai | Yes | None currently | OpenAI-compatible adapter is available; no model is in the verified Free allow-list. Check account terms and pricing. |
| LLM7 | Yes | None currently | OpenAI-compatible adapter is available; no model is in the verified Free allow-list. Check current access and limits.

SambaNova uses the existing direct OpenAI-compatible adapter at `https://api.sambanova.ai/v1`; no gateway/dependency change is required. The current direct OpenAI-compatible base URLs are maintained in `core/gateway.py`; Anthropic uses its Messages API adapter and Cloudflare uses its account-scoped endpoint. The dashboard provider allowlist mirrors supported native adapters.

## Billing labels and policy enforcement

- `core/settings models.py` is the source of the current model list, explicit `FREE_MODELS` allow-list and billing-label classification.
- `core/ai_policy.py` owns per-user account-tier attestations, exact provider/settings model paid consent, and separate image/voice provider consent.
- `core/ai_policy.model_allowed_for_user` is the final authorization check used before routing. A model is eligible only when it is FREE, CONDITIONAL FREE with attestation (or exact paid consent), or explicitly consented as PAID / UNVERIFIED.
- OpenRouter's current Free collection is refreshed at https://openrouter.ai/collections/free-models. AshenAI's hand-curated model choices are snapshots; the `openrouter/free` dynamic route is the safer default when exact model IDs or provider availability change.
- Gemini models remain UNVERIFIED because the API key inherits project billing status and AshenAI cannot inspect whether that project is on a no-billing Free tier or a chargeable paid tier. Users must explicitly consent before use.
- If a provider has no model authorized for the user, it is skipped. An API key, backup key or provider priority entry never grants model billing consent.
- The selected primary route and every fallback route are checked against the same per-user model-consent policy. Internal gateway retry settings cannot authorize a different paid model.
- Groq and SambaNova are CONDITIONAL FREE routes: setup requires an explicit account-tier confirmation, stored per user. Users on a billable tier can instead authorize the exact model as paid. AshenAI cannot inspect the provider's billing dashboard; attestations are user assertions, not live account verification.
- Cloudflare Workers AI chat is not enrolled in the verified Free catalogue because AshenAI cannot verify whether a credential belongs to Workers Free or Workers Paid. It is labelled PAID / UNVERIFIED and requires exact-model consent. The separate Cloudflare image adapter has its own provider/account billing caveats and consent.
- Mistral's official usage-limits documentation says API calls in its Free mode return HTTP 402; its free Vibe/Studio allowance is not free API inference. Mistral API models remain PAID / UNVERIFIED.
- A quota/billing error may advance to another configured provider only when that provider/settings model is already authorized. If no authorized route remains, the request stops with a safe error.
- Paid-model consent does not impose a universal per-user USD budget or provider-side spending cap. Provider charges remain the user's responsibility.

## Error and retry policy

- 401: credential rejected; try another eligible saved credential for the same provider, then another authorized provider where safe.
- 402: account billing/credit exhausted; skip that credential and try another route only if that exact model is eligible or consented. Never upgrade an unapproved Free route to paid.
- 403: permission denied; do not retry another key for the same provider, but a separately authorized provider may be tried.
- 404 / 400 model errors: retry another already-authorized model only when the response explicitly identifies a missing/unavailable model; otherwise report a model/settings panel issue.
- 408 / 429 / 5xx: retry the next eligible key/settings model/provider before output begins; honor numeric or HTTP-date Retry-After headers (bounded to 24 hours) when supplied, otherwise use provider-specific cooldowns. Same-provider alternate models are capped to a small shortlist and are checked against exact consent.
- After the first streamed delta, do not switch provider/settings model. Return an interruption error rather than combining answers.
- Logs must redact API keys and Cloudflare account/token components. Health telemetry stores only purpose-separated HMAC fingerprints derived from MASTER_KEY, counts, status, cooldown, and latency; records are retained for at most 30 days and never contain raw API keys. Rotating MASTER_KEY intentionally makes older fingerprints stop matching; stale rows age out through the retention cleanup.

## Current code paths

- Native gateway: `core/gateway.py`
- Per-model billing labels and consent: `core/ai_policy.py`
- Model/free catalogue: `core/settings models.py`
- Discord setup and model selection: `bot/commands.py`
- Discord provider resolution and fallback routes: `bot/chat.py`
- Encrypted multi-key storage: `core/credentials.py`
- Dashboard BYOK, model consent, Playground, Template Studio and cross-provider fallback: `bot/provider_api.py`
- Dashboard routes: `bot/api.py`
- Dashboard per-model billing labels and consent UI: `website/dashboard/providers.html`, `website/dashboard/providers.js`
- Dashboard direct gateway adapter: `core/dashboard_runtime.py`

## Verification

Regression tests added/updated:

- `tests/test_ai_billing_policy.py`: Per-model billing labels, exact consent, conditional-Free attestation and gateway route guard.
- `tests/test_ai_provider_failover.py`: cross-provider fallback and no switching after streamed output.
- `tests/test_dashboard_provider_keys.py`: personal-key rotation, no global-key fallback, and cross-provider dashboard failover.
- `tests/test_gateway_key_rotation.py`: same-provider credential rotation.
- `tests/test_free_defaults.py`: current Model billing labels, exact consent and Discord selection behavior.

GitHub Actions is the authoritative verification path. Do not mark deployment complete based only on a successful commit; check the Tests workflow and Docker build separately.

## Known limitations / follow-up work

- Provider and model discovery is refreshed automatically into `data/provider-intelligence.json` from the open-free status feed and mnfst catalog/evidence feed. Discovered model IDs are merged into the catalog for existing native adapters and shown in Dashboard → My AI Providers. Imported entries remain discovery-only: they are not automatically Free, routable, or connectable. Official billing verification and deliberate adapter implementation remain manual approval gates.
- Free quotas are provider-managed and often project/settings model specific. AshenAI can stop before intentionally selecting a paid model, but cannot guarantee a provider will not change its own billing rules or retroactively charge for an allowance that the provider labels free.
- Exact-model consent does not impose a universal per-user USD budget or spend ceiling. Add provider pricing metadata and enforce a configurable per-user budget before presenting paid usage as cost-controlled.
- Dashboard and Discord share consent policy and routing candidates. Discord setup intentionally shows only connectable integrations and saved-connection indicators; the Dashboard provides the browsable discovery catalog. Neither surface can guarantee live provider quota or account-specific billing.
- Bifrost is not configured as an active production inference gateway in this repository. Keep the native gateway unless a later measured need justifies an optional proxy.


## Official billing-source recheck — 26 December 2026

The latest official source findings are maintained in [PROVIDER_BILLING_VERIFICATION_2026-12-18.md](PROVIDER_BILLING_VERIFICATION_2026-12-18.md). Important corrections:

- Cerebras' $5 Free Trial credit requires a verified payment method, expires after 30 days, and is not a permanent free API tier. Cerebras remains PAID / UNVERIFIED in AshenAI; exact-model consent is required.
- Mistral Free mode includes no API usage; API requests fail with HTTP 402 until API billing is enabled. Mistral remains PAID / UNVERIFIED; exact-model consent is required.
- Cloudflare Workers AI provides 10,000 Neurons/day at no charge; Workers Free fails beyond the allocation, while Workers Paid bills overage. AshenAI cannot inspect account plan or aggregate account-wide usage.
- Z.AI GLM-Image is priced at $0.015/image and requires a per-end-user user_id. Personal keys are PAID / UNVERIFIED and require exact provider consent; shared operator keys remain quota-capped and may incur charges.
- Deepgram Flux TTS has promotional starting credits but is priced per 1,000 characters for ongoing use. The fixed voice remains flux-cliff-en (Cliff, American, male).
- OpenRouter's explicit `:free` model variants have $0 inference pricing. Request caps depend on provider/settings model and account credit state; use `openrouter/free` or `:free` routes as reviewed FREE routes.
- Groq, Gemini and SambaNova advertise free tiers, but their account/project billing tier is not visible from the API key. Groq and SambaNova are CONDITIONAL FREE with account-tier attestation; Gemini remains UNVERIFIED until reliable tier verification is available.

## Conditional Free-tier provider enrollment (26 December 2026)

FREE is not synonymous with a provider brand. It is a reviewed model route plus any required account-tier condition.

| Provider | FREE / CONDITIONAL FREE model IDs | Condition required by provider |
|---|---|---|
| OpenRouter | `openrouter/free` and explicit `:free` variants | Explicit zero-price free route; provider rate limits and balance rules still apply. |
| Groq | `openai/gpt-oss-120b`, `openai/gpt-oss-20b`, `qwen/qwen3.8-27b` | Account must remain on Free plan; Developer tier is usage-billed and requires a payment method. Setup requires the user to confirm the Free plan and no linked payment method. |
| SambaNova | `gpt-oss-120b`, `gemma-4-31B-it` | Official docs say Free Tier applies with no payment method; Developer Tier applies when one is linked. Setup requires explicit confirmation. |

Gemini remains UNVERIFIED in AshenAI until account eligibility can be verified reliably. Google support documentation confirms that some projects return 403 because Free-tier access is unavailable, even when model listing succeeds. Cloudflare Workers AI chat remains outside the verified FREE catalogue because a Workers Paid account can incur overage beyond its daily allocation; exact-model consent is required. Discovery feeds remain informational and never enroll models automatically.

**Important:** AshenAI cannot inspect a provider's billing dashboard or guarantee that an account has not been upgraded after setup. The setup confirmation is an explicit user attestation, not a live billing-plan check. If a provider account is upgraded or a payment method is linked later, revoke the Free-tier attestation and either re-confirm a verified no-charge account or explicitly authorize the model as paid. Automatic fallback never selects an unapproved PAID or UNVERIFIED model.

Official evidence:
- Groq billing tiers: https://console.groq.com/docs/billing-faqs
- Groq Free/Developer rate limits: https://console.groq.com/docs/rate-limits
- SambaNova tier conditions and per-model quotas: https://docs.sambanova.ai/docs/en/settings models/rate-limits
- OpenRouter zero-price free variants and limits: https://openrouter.ai/docs/api_reference/limits
- Gemini Free-tier availability may be denied per project: https://ai.google.dev/gemini-api/docs/billing


## Runtime failover visibility

When a chat request succeeds on a later authorized provider/settings model route, the Discord response footer identifies the route that actually answered and now adds a concise automatic-fallback notice for the previous failed route. The notice maps common provider failures (invalid credential, billing/quota, permission, unavailable model, rate limit, and upstream outage) to a plain-language reason and points the user to `/settings panel → AI Chat Providers` for review.

This is informational only: it does not expose credentials, automatically authorize a model, or change the routing policy. The gateway still switches routes only before the first response token is emitted. Paid or unverified fallback remains disabled unless the user separately enables paid auto-failover and has authorized the exact fallback model. Free-tier attestations and exact model consent are checked again at execution time.

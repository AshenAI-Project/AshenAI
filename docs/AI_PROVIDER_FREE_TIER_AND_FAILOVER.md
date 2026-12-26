# AshenAI AI Gateway: Free/Paid Provider Policy and Failover

Updated: 2026-12-26

## Product rules

1. **Free is the default.** A user with no saved billing-mode preference is treated as Free.
2. **Paid is opt-in.** A user must explicitly select Paid in Discord with `/aimode paid` or in Dashboard → My AI Providers → AI billing mode.
3. **No silent spending.** Free mode only allows models explicitly present in the free-model catalogue. It never switches to a paid model when free quota is exhausted.
4. **Fail over only to the user's configured providers.** The gateway tries the current provider's eligible models/credentials, then the next configured provider in the user's priority order. A provider with no eligible Free model is skipped in Free mode.
5. **No mid-stream provider switching.** If a response has already emitted a token, AshenAI stops rather than mixing two partial answers.
6. **Credential isolation.** Discord and Dashboard requests use the signed-in user's saved key(s) for personal BYOK. The operator's global OpenRouter key remains a Discord-only owner fallback; dashboard inference must never use it.
7. **No default external gateway dependency.** AshenAI's native in-process Python gateway remains the control plane. Bifrost and LiteLLM are not mandatory runtime sidecars; this keeps the bot compatible with the constrained Wispbyte host.

## Shared Discord free route vs optional starter backend

These are separate systems and must not be described as one daily starter allowance:

- **Operator-global OpenRouter fallback:** a Discord-only route using the operator's OpenRouter key and the fixed `openrouter/free` model. It is subject to persistent daily request/token caps and a concurrency gate. It may be unavailable after its limits are reached. It is not used by dashboard inference.
- **Optional starter backend:** a separate OpenAI-compatible backend controlled by `STARTER_ENABLED`, `STARTER_URL`, and `STARTER_KEY`. It is disabled by default and is not currently offered. Do not present it as an available free trial unless the owner explicitly configures it, confirms provider terms, and enables it.
- **Personal BYOK:** uses the requesting user's own provider credentials. Dashboard inference is personal-key-only.

The `/starter` command reports whether the optional starter backend is available. `/mode` summarizes the chat route and setup choices. `/aimode` controls Free/Paid eligibility for personal provider models; it does not enable the starter backend or alter the operator-global route.

## User experience

### Discord

- `/setup` → AI Chat Providers: connect a provider and choose a model. Free models are listed first; paid models are labelled as paid.
- The provider key is tested before being saved encrypted.
- In Free mode, a paid model is rejected before the test request is sent.
- `/aimode free`: returns the account to Free mode and disables paid-model routes.
- `/aimode paid`: explicitly enables paid models for that user's personal Discord requests. Provider usage and charges are billed by the provider to the user's own account.
- `/model`: view or select the current model. Paid model selections are rejected in Free mode.
- The existing fallback-order control determines the user's configured provider priority.

### Website Dashboard

- Dashboard → My AI Providers has a separate Free/Paid mode control.
- The mode is saved per Discord user in the local SQLite `meta` table under `ai_billing_mode:<user_id>`; absent or invalid values normalize to Free.
- Dashboard provider keys are tested and encrypted; Playground and Template Studio use only the authenticated user's saved key pool. Conditional Free routes are hidden from the dashboard's Free-eligible model flags until the user has confirmed the provider plan through Discord /setup.
- The dashboard gateway can rotate among that user's configured providers in priority order. It returns the provider/model that actually answered.
- The dashboard never reads or falls back to the operator's global Discord OpenRouter key.
- Free-mode model eligibility is checked before testing/sending a dashboard request. Paid mode is required for a paid model.

## Provider support in the current native gateway

Provider IDs are grounded in `core/gateway.py` and `core/models.py`. The native gateway currently supports 21 provider IDs: OpenAI, Anthropic, OpenRouter, Groq, Google Gemini, DeepSeek, Mistral, Together AI, Cerebras, Cohere, Cloudflare Workers AI, xAI, Fireworks AI, DeepInfra, SambaNova, NVIDIA NIM, Hugging Face Inference Providers, Chutes, SiliconFlow, Z.ai, and LLM7. Availability, model IDs, quota, and pricing can change; a valid API key does not guarantee a free allowance.

| Provider | Native adapter | Free-mode catalogue | Notes |
|---|---:|---:|---|
| OpenRouter | Yes | `openrouter/free` and explicit `:free` variants only | Dynamic free router preferred. Explicit `:free` model variants have $0 inference pricing; request caps depend on provider/model and credits purchased. A negative account credit balance can still return HTTP 402. Do not hard-code one daily limit. |
| Groq | Yes | Conditional Free: `openai/gpt-oss-120b`, `openai/gpt-oss-20b`, `qwen/qwen3.8-27b` | User must confirm the Groq Free plan is active and Developer tier is not enabled. AshenAI stores a per-user attestation and blocks the route until confirmed. Developer tier requires a valid payment method and bills token usage. |
| Google Gemini | Yes | None — Paid mode only | Free eligibility and billing tier are project/account-specific; API keys inherit the project's billing status. AshenAI cannot inspect it. |
| Cloudflare Workers AI | Yes | None — Paid mode only | Cloudflare provides 10,000 Neurons/day at no charge. Workers Free fails requests after the allocation; Workers Paid bills overage at $0.011/1,000 Neurons. AshenAI cannot detect account plan from the API key, so Cloudflare chat is excluded from Free mode to prevent possible overage charges. Credential format is `ACCOUNT_ID|API_TOKEN`. |
| SambaNova | Yes | Conditional Free: `gpt-oss-120b`, `gemma-4-31B-it` | User must confirm no payment method is linked. AshenAI stores a per-user attestation and blocks the route until confirmed. Hosted models are Preview/evaluation only. |
| Cohere | Yes | None currently | Trial and production key types are not reliably distinguished by AshenAI. Paid-mode only until trial eligibility can be verified. |
| OpenAI | Yes | None | Paid API usage; Paid mode only. |
| Anthropic | Yes | None | Paid API usage; Paid mode only. |
| DeepSeek | Yes | None | Paid API usage; Paid mode only unless a provider publishes a no-charge API model and it is explicitly added to the catalogue. |
| Mistral | Yes | None | Do not label API usage as permanently free; Paid mode only. |
| Together AI | Yes | None | Paid API usage; Paid mode only. |
| Cerebras | Yes | None | Do not treat temporary credits as a permanent free tier; Paid mode only in the current catalogue. |
| xAI | Yes | None | Grok API through OpenAI-compatible chat endpoint; Paid mode only. |
| Fireworks AI | Yes | None | OpenAI-compatible hosted model inference; Paid mode only. |
| DeepInfra | Yes | None | OpenAI-compatible API at `/v1/openai`; Paid mode only. |
| NVIDIA NIM | Yes | None | OpenAI-compatible hosted NIM endpoint; Paid mode only. |
| Hugging Face Inference Providers | Yes | None | Router supports OpenAI-compatible chat completions; provider billing applies, Paid mode only. |
| Chutes | Yes | None currently | OpenAI-compatible adapter is available; no model is in the verified Free allow-list. Check account terms and pricing. |
| SiliconFlow | Yes | None currently | OpenAI-compatible adapter is available; no model is in the verified Free allow-list. Check account terms and pricing. |
| Z.ai | Yes | None currently | OpenAI-compatible adapter is available; no model is in the verified Free allow-list. Check account terms and pricing. |
| LLM7 | Yes | None currently | OpenAI-compatible adapter is available; no model is in the verified Free allow-list. Check current access and limits.

SambaNova uses the existing direct OpenAI-compatible adapter at `https://api.sambanova.ai/v1`; no gateway/dependency change is required. The current direct OpenAI-compatible base URLs are maintained in `core/gateway.py`; Anthropic uses its Messages API adapter and Cloudflare uses its account-scoped endpoint. The dashboard provider allowlist mirrors supported native adapters.

## Free catalogue and policy enforcement

- `core/models.py` is the source of the current model list and explicit `FREE_MODELS` allow-list.
- `core/ai_policy.py` normalizes billing mode, reads/writes per-user mode, checks model eligibility, and chooses fallback models.
- Free eligibility is allow-list based, not inferred from a provider's name or whether the provider offers a free chat app. Groq and SambaNova additionally require a per-user account-tier attestation; unconfirmed keys are excluded from Discord routing, fallback chains and Dashboard inference.
- OpenRouter's current Free collection is refreshed at https://openrouter.ai/collections/free-models. AshenAI's hand-curated model choices are snapshots; the `openrouter/free` dynamic route is the safer default when exact model IDs or provider availability change.
- Gemini models remain Paid-mode only because the API key inherits project billing status and AshenAI cannot inspect whether that project is on a no-billing Free tier or a chargeable paid tier.
- If a provider has no Free model, it is skipped in Free mode. The gateway never sends a paid-only provider/model in Free mode.
- The primary route's billing mode governs the entire fallback chain. A stale or malformed fallback entry cannot upgrade a Free request to Paid mode; it is reduced to that provider's verified Free model or skipped.
- Groq and SambaNova are conditional Free routes: setup requires an explicit account-tier confirmation, stored per user. That attestation gates Discord routing, cross-provider fallback and Dashboard inference. AshenAI cannot inspect the provider's billing dashboard, so users must repeat setup confirmation if their provider plan changes.
- Cloudflare Workers AI chat is intentionally excluded from the Free allow-list because AshenAI cannot verify whether a credential belongs to Workers Free or Workers Paid. Workers Free requests fail after the 10,000-Neuron daily allocation; Workers Paid accounts are billed for overage. Users may connect Cloudflare in Paid mode, but should use a Workers Free account if they require a hard no-charge provider boundary. The separate Cloudflare image adapter remains available under its own provider/account billing caveats.
- Mistral's official usage-limits documentation says API calls in its Free mode return HTTP 402; its free Vibe/Studio allowance is not free API inference. Do not include Mistral API models in Free mode unless Mistral changes its API pricing policy.
- A Free provider's quota/billing error can advance to the next configured Free provider; when all configured Free routes fail, the request stops with a safe error.
- Paid mode permits the selected paid model and configured paid-provider fallbacks. Provider charges remain the user's responsibility; no operator budget or provider-side billing cap is assumed.

## Error and retry policy

- 401/403: credential rejected; mark the credential unhealthy and try the next eligible saved credential/provider where safe.
- 402: billing/credit exhausted; Free mode may try another eligible Free provider, but never a paid route.
- 404/400 model errors: do not blindly retry a different billing tier; report a model/setup issue.
- 408/429/5xx: retry the next eligible model/key/provider before output begins; honor provider cooldown state where available.
- After the first streamed delta, do not switch provider/model. Return an interruption error rather than combining answers.
- Logs must redact API keys and Cloudflare account/token components. Health telemetry stores only one-way key fingerprints, counts, status, cooldown, and latency.

## Current code paths

- Native gateway: `core/gateway.py`
- Free/Paid policy: `core/ai_policy.py`
- Model/free catalogue: `core/models.py`
- Discord setup and `/aimode`: `bot/commands.py`
- Discord provider resolution and fallback routes: `bot/chat.py`
- Encrypted multi-key storage: `core/credentials.py`
- Dashboard BYOK, mode API, Playground, Template Studio and cross-provider fallback: `bot/provider_api.py`
- Dashboard routes: `bot/api.py`
- Dashboard provider-mode UI: `website/dashboard/providers.html`, `website/dashboard/providers.js`
- Dashboard direct gateway adapter: `core/dashboard_runtime.py`

## Verification

Regression tests added/updated:

- `tests/test_ai_billing_policy.py`: Free default, explicit Paid opt-in, allow-list and gateway route guard.
- `tests/test_ai_provider_failover.py`: cross-provider fallback and no switching after streamed output.
- `tests/test_dashboard_provider_keys.py`: personal-key rotation, no global-key fallback, and cross-provider dashboard failover.
- `tests/test_gateway_key_rotation.py`: same-provider credential rotation.
- `tests/test_free_defaults.py`: current Free model catalogue and Discord selection behavior.

GitHub Actions is the authoritative verification path. Do not mark deployment complete based only on a successful commit; check the Tests workflow and Docker build separately.

## Known limitations / follow-up work

- Provider and model discovery is now refreshed daily into `data/provider-intelligence.json` from the open-free status feed and mnfst catalog/evidence feed. Discovered model IDs are merged into the catalog for existing native adapters and shown in Dashboard → My AI Providers. Imported entries remain discovery-only: they are not automatically Free, routable, or connectable. Official billing verification and deliberate adapter implementation remain manual approval gates.
- Free quotas are provider-managed and often project/model specific. AshenAI can stop before intentionally selecting a paid model, but cannot guarantee a provider will not change its own billing rules or retroactively charge for an allowance that the provider labels free.
- Paid mode currently has no universal per-user USD budget or spend ceiling. Add provider pricing metadata and enforce a configurable per-user budget before presenting this as cost-controlled Paid mode.
- Dashboard and Discord share policy and provider priority, but they do not yet expose one unified visual provider registry with live quota and cost estimates.
- Bifrost is not configured as an active production inference gateway in this repository. Keep the native gateway unless a later measured need justifies an optional proxy.


## Official billing-source recheck — 26 December 2026

The latest official source findings are maintained in [PROVIDER_BILLING_VERIFICATION_2026-12-18.md](PROVIDER_BILLING_VERIFICATION_2026-12-18.md). Important corrections:

- Cerebras' $5 Free Trial credit requires a verified payment method, expires after 30 days, and is not a permanent free API tier. Cerebras remains Paid-mode only in AshenAI.
- Mistral Free mode includes no API usage; API requests fail with HTTP 402 until API billing is enabled. Mistral remains Paid-mode only.
- Cloudflare Workers AI provides 10,000 Neurons/day at no charge; Workers Free fails beyond the allocation, while Workers Paid bills overage. AshenAI cannot inspect account plan or aggregate account-wide usage.
- Z.AI GLM-Image is priced at $0.015/image and requires a per-end-user user_id. Personal keys are Paid-mode only; shared operator keys remain quota-capped and may incur charges.
- Deepgram Flux TTS has promotional starting credits but is priced per 1,000 characters for ongoing use. The fixed voice remains flux-cliff-en (Cliff, American, male).
- OpenRouter's explicit `:free` model variants have $0 inference pricing. Request caps depend on provider/model and account credit state; use `openrouter/free` or `:free` routes only in personal Free mode.
- Groq, Gemini and SambaNova advertise free tiers, but their account/project billing tier is not visible from the API key. AshenAI keeps them Paid-mode only until reliable tier verification is available.

## Conditional Free-tier provider enrollment (26 December 2026)

Free mode is not synonymous with a provider brand. It is a model route plus an account-tier condition.

| Provider | Free-mode model IDs | Condition required by provider |
|---|---|---|
| OpenRouter | `openrouter/free` and explicit `:free` variants | Explicit zero-price free route; provider rate limits and balance rules still apply. |
| Groq | `openai/gpt-oss-120b`, `openai/gpt-oss-20b`, `qwen/qwen3.8-27b` | Account must remain on Free plan; Developer tier is usage-billed and requires a payment method. Setup requires the user to confirm the Free plan and no linked payment method. |
| SambaNova | `gpt-oss-120b`, `gemma-4-31B-it` | Official docs say Free Tier applies with no payment method; Developer Tier applies when one is linked. Setup requires explicit confirmation. |

Gemini remains Paid/Unknown in AshenAI until account eligibility can be verified reliably. Google support documentation confirms that some projects return 403 because Free-tier access is unavailable, even when model listing succeeds. Cloudflare Workers AI chat remains excluded from personal Free mode because a Workers Paid account can incur overage beyond its daily allocation. Discovery feeds remain informational and never enroll models automatically.

**Important:** AshenAI cannot inspect a provider's billing dashboard or guarantee that an account has not been upgraded after setup. The setup confirmation is an explicit user attestation, not a live billing-plan check. If a provider account is upgraded or a payment method is linked later, remove that key from Free-mode use or switch the provider back to a verified no-charge account. Free-mode routing never falls back to a paid model.

Official evidence:
- Groq billing tiers: https://console.groq.com/docs/billing-faqs
- Groq Free/Developer rate limits: https://console.groq.com/docs/rate-limits
- SambaNova tier conditions and per-model quotas: https://docs.sambanova.ai/docs/en/models/rate-limits
- OpenRouter zero-price free variants and limits: https://openrouter.ai/docs/api_reference/limits
- Gemini Free-tier availability may be denied per project: https://ai.google.dev/gemini-api/docs/billing


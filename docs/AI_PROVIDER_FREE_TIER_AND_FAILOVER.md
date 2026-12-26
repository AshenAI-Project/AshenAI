# AshenAI AI Gateway: Free/Paid Provider Policy and Failover

Updated: 2026-12-18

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
- Dashboard provider keys are tested and encrypted; Playground and Template Studio use only the authenticated user's saved key pool.
- The dashboard gateway can rotate among that user's configured providers in priority order. It returns the provider/model that actually answered.
- The dashboard never reads or falls back to the operator's global Discord OpenRouter key.
- Free-mode model eligibility is checked before testing/sending a dashboard request. Paid mode is required for a paid model.

## Provider support in the current native gateway

Provider IDs are grounded in `core/gateway.py` and `core/models.py`. The native gateway currently supports 21 provider IDs: OpenAI, Anthropic, OpenRouter, Groq, Google Gemini, DeepSeek, Mistral, Together AI, Cerebras, Cohere, Cloudflare Workers AI, xAI, Fireworks AI, DeepInfra, SambaNova, NVIDIA NIM, Hugging Face Inference Providers, Chutes, SiliconFlow, Z.ai, and LLM7. Availability, model IDs, quota, and pricing can change; a valid API key does not guarantee a free allowance.

| Provider | Native adapter | Free-mode catalogue | Notes |
|---|---:|---:|---|
| OpenRouter | Yes | `openrouter/free` plus current Nemotron 3 Ultra, Nemotron 3.5 Super VL/Lightning, Recursive Flint 1.1, Nemotron Nano Omni, Liquid LFM 3.1, and GLM free variants | Dynamic free router preferred; curated chat model IDs refreshed from OpenRouter's free collection. OpenRouter free-model daily caps and account eligibility are account-dependent. Its key metadata API exposes the current free_model_daily_requests limit/remaining fields; a negative account credit balance can return HTTP 402 even for free models. Do not hard-code one daily limit for all accounts. |
| Groq | Yes | GPT-OSS 120B/20B and Qwen model entries | Free tier with organization/model-specific rate limits; the Developer tier is pay-as-you-go. |
| Google Gemini | Yes | Flash / Flash-Lite entries | Free eligibility and quotas depend on project/model. |
| Cloudflare Workers AI | Yes | None — Paid mode only | Cloudflare provides 10,000 Neurons/day at no charge. Workers Free fails requests after the allocation; Workers Paid bills overage at $0.011/1,000 Neurons. AshenAI cannot detect account plan from the API key, so Cloudflare chat is excluded from Free mode to prevent possible overage charges. Credential format is `ACCOUNT_ID|API_TOKEN`. |
| SambaNova | Yes | `gpt-oss-120b`, `gemma-4-31B-it` | Official SambaNova rate-limit docs list a cardless Free Tier: 20 RPM, 20 requests/day, 200,000 tokens/day. Do not attach a payment method (that moves the account to Developer tier). Official docs state hosted models are Preview/evaluation only and may be removed; use as an opt-in user-key fallback, not guaranteed production capacity. |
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
- Free eligibility is allow-list based, not inferred from a provider's name or whether the provider offers a free chat app.
- OpenRouter's current Free collection is refreshed at https://openrouter.ai/collections/free-models. AshenAI's hand-curated model choices are snapshots; the `openrouter/free` dynamic route is the safer default when exact model IDs or provider availability change.
- AshenAI cannot inspect whether a user's Gemini project has billing enabled. In Free mode, use a Google AI Studio project that is genuinely on the no-billing Free tier; a paid-billed project may charge for the same model. Free mode blocks paid model IDs but cannot override the provider account's own billing plan.
- If a provider has no Free model, it is skipped in Free mode. The gateway never sends a paid-only provider/model in Free mode.
- The primary route's billing mode governs the entire fallback chain. A stale or malformed fallback entry cannot upgrade a Free request to Paid mode; it is reduced to that provider's verified Free model or skipped.
- SambaNova Free mode is limited to `gpt-oss-120b` and `gemma-4-31B-it`, based on its official rate-limit table (20 RPM, 20 RPD, 200,000 TPD); do not attach a payment method, as that changes the account tier. SambaNova currently labels hosted models Preview/evaluation only and says they may be removed, so treat it as an extra user-key fallback rather than production SLA.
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


## Official billing-source recheck — 18 December 2026

The latest official source findings are maintained in [PROVIDER_BILLING_VERIFICATION_2026-12-18.md](PROVIDER_BILLING_VERIFICATION_2026-12-18.md). Important corrections:

- Cerebras' $5 Free Trial credit requires a verified payment method, expires after 30 days, and is not a permanent free API tier. Cerebras remains Paid-mode only in AshenAI.
- Mistral Free mode includes no API usage; API requests fail with HTTP 402 until API billing is enabled. Mistral remains Paid-mode only.
- Cloudflare Workers AI provides 10,000 Neurons/day at no charge; Workers Free fails beyond the allocation, while Workers Paid bills overage. AshenAI cannot inspect account plan or aggregate account-wide usage.
- Zhipu's current official pricing page does not establish CogView image generation as permanently free. Do not label it as explicitly free.
- Deepgram Flux TTS has promotional starting credits but is priced per 1,000 characters for ongoing use. The fixed voice remains flux-cliff-en (Cliff, American, male).
- OpenRouter free-model daily limits are exposed per account through its key metadata API; do not assume one universal request cap.

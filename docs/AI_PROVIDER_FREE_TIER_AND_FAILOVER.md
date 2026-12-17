# AshenAI AI Provider Free-Tier Catalog and Failover Plan

Updated: 2026-12-18

This document distinguishes genuinely free API allowances from trials, paid APIs, and free chat-app subscriptions. Provider quotas are account-, model-, region-, and time-dependent; AshenAI must treat the provider's live response and the user's dashboard as authoritative.

## Providers integrated for personal BYOK

| Provider | Access type | Free model/catalog behavior | Setup requirement | Runtime policy |
|---|---|---|---|---|
| Google Gemini API | Conditional free API tier | Free-tier models include the current Flash / Flash-Lite family where the user's project is eligible. Exact models and quotas vary by project. | Google AI Studio API key | Try the configured free model list; a project-level 403/429 advances to the next configured provider. |
| Groq | Free API plan | Model-specific free request/token limits. Current published model IDs include GPT-OSS 120B/20B and Qwen 3.8 27B. | GroqCloud API key | Try the configured free models in order; respect provider-side quota and cooldown errors. |
| OpenRouter | Free model routes | `openrouter/free` dynamically selects an available free model. Explicit `:free` variants are also available, but their catalogue changes. | Personal OpenRouter API key or personal OAuth | Prefer `openrouter/free`; do not pin stale free model IDs. The user's own OpenRouter credential is required for personal fallback. |
| Cloudflare Workers AI | Daily free allocation | 10,000 Neurons/day on Workers Free; usage above the allowance requires a paid plan. Some models require paid billing even within the wider catalog. | Cloudflare Account ID plus an API token with AI Read permission | Setup accepts `ACCOUNT_ID|API_TOKEN` in the private modal. The gateway builds the account-scoped OpenAI-compatible endpoint and redacts both parts from error logs. |
| Cohere | Limited free trial key | Trial keys are free but capped at 1,000 API calls/month; chat models have per-model request limits. This is a trial allowance, not unlimited permanent free access. | Cohere trial API key | Optional backup only. It participates in failover only after the user explicitly connects it. |

### Verified provider references

- Google Gemini pricing: https://ai.google.dev/gemini-api/docs/pricing
- Google Gemini rate limits: https://ai.google.dev/gemini-api/docs/rate-limits
- Groq model catalog: https://console.groq.com/docs/models
- Groq rate limits: https://console.groq.com/docs/rate-limits
- OpenRouter free model catalogue: https://openrouter.ai/collections/free-models
- OpenRouter rate limits: https://openrouter.ai/docs/api-reference/limits
- Cloudflare Workers AI pricing: https://developers.cloudflare.com/workers-ai/platform/pricing/
- Cloudflare Workers AI limits: https://developers.cloudflare.com/workers-ai/platform/limits/
- Cohere API key types and rate limits: https://docs.cohere.com/docs/rate-limits

## Not advertised as permanent free API providers

| Provider | Why it is not in the automatic free-tier chain |
|---|---|
| Mistral API | Mistral's current documentation says Free mode includes Vibe/Studio allowance but no API usage; API calls fail with HTTP 402 until pay-as-you-go or an API-enabled plan is active. |
| SambaNova Cloud | Its current Free plan page asks users to add a payment method and purchase credits. Do not label this as a no-payment free API quota. |
| NVIDIA NIM hosted API catalog | Developer Program access is free for prototyping, research, development, and testing; NVIDIA says production use requires an AI Enterprise license. Keep it as an optional development integration, not a public production failover default. |
| Cerebras trial | Treat any starter credits as temporary trial credit, not a permanent free tier. Add only after confirming current signup and expiry requirements. |
| OpenAI, Anthropic, DeepSeek, Together AI | Useful BYOK providers, but their ordinary API usage is paid. They remain selectable for users who intentionally configure paid billing; they are not part of the free-only automatic chain. |

References:
- Mistral API usage and limits: https://docs.mistral.ai/admin/billing-usage/usage-limits
- SambaNova plans: https://cloud.sambanova.ai/plans
- NVIDIA NIM API access and production licensing: https://docs.api.nvidia.com/nim/docs/product

## Runtime behavior

1. A user connects multiple providers from `/setup → AI Chat Providers`. Each key is tested before being saved encrypted.
2. The newest connected provider becomes primary. The **Fallback order** control lets the user select another connected free-tier provider as primary without entering the key again.
3. The gateway tries free models within the primary provider. A provider in the free catalog is never silently switched to a paid model.
4. If the provider is rate-limited, out of quota/credit, rejects the credential, or is temporarily unavailable, the gateway tries the next explicitly connected provider in that user's order.
5. A provider switch is allowed only before the first response token is emitted. If a stream fails after output begins, AshenAI stops instead of concatenating two model answers.
6. Each provider route uses only that user's own saved credential(s). Keys are encrypted at rest; only one-way fingerprints are retained in in-memory health telemetry.
7. The existing operator OpenRouter key remains a Discord-only final fallback after the configured user provider chain is exhausted. Dashboard traffic must never use the operator's global Discord key.

## Current implementation notes

- Direct adapters: Groq, Gemini, OpenRouter, Cohere, and Cloudflare Workers AI, plus existing paid BYOK adapters.
- Free model catalog: OpenRouter dynamic route, Groq GPT-OSS/Qwen, Gemini Flash/Flash-Lite, Cloudflare Workers AI free-allocation models, and Cohere trial models.
- Cohere is explicitly a limited trial; it should be displayed with a trial label in setup/help text.
- Google free-tier availability is conditional. The connection test is authoritative; a valid key can still lack free-tier entitlement.
- Cloudflare credential input is `ACCOUNT_ID|API_TOKEN`. Do not ask users to paste account secrets into public chat.
- The current fallback order is per Discord user and stored in the local SQLite `meta` table. Dashboard BYOK storage and routing are a separate surface and must use only dashboard-owned credentials.
- Test file added: `tests/test_ai_provider_failover.py`. Run it in the repository CI/runtime before treating the feature as production-verified.

## Recommended next steps

1. Add the same provider registry, credential ownership, free-model policy, and fallback order to the dashboard API; never read the Discord global key from dashboard routes.
2. Add live model discovery per user's own credential. Cache provider model lists briefly, filter out models not confirmed free, and keep provider-provided pricing metadata.
3. Add provider quota telemetry using response headers and retry-after values. Persist only counters/status timestamps, never raw keys.
4. Add user controls for enable/disable, primary provider, fallback order, and free-only versus explicit paid mode. Default to free-only.
5. Add integration tests for every provider's exact base URL, auth shape, model IDs, 401/402/403/404/429/5xx behavior, retry-after, and mid-stream errors.
6. Add an admin-visible provider health dashboard that shows provider/model, remaining quota when exposed, cooldown, latency, and last error without exposing credentials.
7. Keep global operator keys isolated to Discord-only traffic; require a user-owned credential or OAuth session for every dashboard inference request.

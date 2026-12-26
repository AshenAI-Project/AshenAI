## Current correction — 26 December 2026

Account-tier safety correction: Groq, Gemini and SambaNova were removed from AshenAI's personal Free allow-list. Their free tiers depend on account/project billing state that cannot be inspected from the API key. They remain classified as PAID / UNVERIFIED and require exact provider/model consent before use; AshenAI has no global Free/Paid mode command. Personal Free-eligible routing now uses OpenRouter's explicit `openrouter/free` route and `:free` model variants only. Official tier evidence: https://console.groq.com/docs/billing-faqs, https://ai.google.dev/gemini-api/docs/billing, https://docs.sambanova.ai/docs/en/models/rate-limits. OpenRouter free model documentation: https://openrouter.ai/docs/api_reference/limits and https://openrouter.ai/docs/faq.


The 18 December Zhipu image row below is historical and is superseded. Current Z.AI documentation now specifies `POST https://api.z.ai/api/paas/v4/images/generations` with model `glm-image` and a required per-end-user `user_id`; the current pricing page lists GLM-Image at **$0.015 per image**. AshenAI now treats this image route as paid, blocks personal Z.AI image keys in Free mode, and allows them only after the user explicitly consents to that exact provider/model or media route in `/setup`. Shared operator keys remain subject to the shared per-user daily quota.

The current key portal is https://z.ai/manage-apikey/apikey-list and the current API base is `https://api.z.ai/api/paas/v4`. Z.AI's pricing page still lists some free text models, but AshenAI does not treat them as verified Free routes; account eligibility, key-creation requirements and overage conditions remain unverified.

Sources: https://docs.z.ai/api-reference/image/generate-image and https://docs.z.ai/guides/overview/pricing.

# Provider billing and media API verification

**Verified:** 18 December 2026  
**Purpose:** Prevent AshenAI code and setup guides from treating a trial, promotional credit, or free consumer app as a permanently free API tier.

## Policy

- A working API key is not proof that API usage is free.
- A provider's free tier, trial credit, rate limits and model availability are account- and region-dependent unless the provider explicitly documents otherwise.
- If a provider API key does not reveal whether the account is on a free or paid billing tier, AshenAI must not assume the key is free. The current personal BYOK Free allow-list is limited to OpenRouter's explicit free routes.
- AshenAI cannot inspect every provider's billing tier from an API key. Free mode therefore uses a curated model allow-list, but it cannot override a provider account that has billing enabled.
- Media providers are configured separately from chat Free/Paid routing. Shared image/voice credentials have internal daily caps, but those caps do not guarantee that the provider account itself will never bill.
- Do not mark a provider/model as Free based only on its brand, a trial credit, an account signup promotion, or a successful connection test.

## Verified provider facts

| Provider | Current official documentation | AshenAI treatment |
|---|---|---|
| Cloudflare Workers AI image | FLUX.1 Schnell model ID is @cf/black-forest-labs/flux-1-schnell. Workers AI includes a daily no-charge allocation, while Workers Paid bills overage. | Personal keys are PAID / UNVERIFIED and require exact provider/model consent because AshenAI cannot inspect the account plan or total account-wide neuron usage. Shared operator keys are owner-funded, quota-capped, and may still incur provider charges. |
| Z.AI image | Current API reference uses `POST /api/paas/v4/images/generations`, model `glm-image`, 1280x1280 and a required per-end-user `user_id`. Pricing lists $0.015 per image. | Personal keys are PAID / UNVERIFIED and require exact provider/model consent. Shared operator keys may incur provider charges and remain capped by the shared per-user daily quota. |
| AI Horde | Volunteer-powered community GPU queue; worker availability and wait times vary. | Anonymous/free community image fallback. No uptime or generation-time guarantee; queue is bounded and can fail safely. |
| fal.ai FLUX Schnell | Official model documentation lists `fal-ai/flux/schnell`, API-key authentication, a queued request/status/result lifecycle, and an image URL result. The official model page lists $0.003 per megapixel and rounds image billing up to the nearest megapixel; recheck the live price before use. | Supported image adapter. Treat usage as billable; check the current model price and account balance before use. Never add fal.ai to the Free allow-list based on successful inference. |
| Deepgram Flux TTS | Flux TTS uses POST /v2/speak for batch audio and WebSocket for streaming. flux-cliff-en is Cliff, American, male. Pricing lists $0.045 per 1,000 characters; advertised starting credits are promotional. | Personal Deepgram keys are PAID / UNVERIFIED and require explicit consent for the Great Sage voice provider. The shared Great Sage voice remains a fixed operator-managed route with a 10-per-user daily cap; this cap does not guarantee the operator's provider account is free. |
| Google Gemini API | New accounts may begin on the Free Tier for certain models; projects inherit the billing tier of their linked billing account. Paid tiers use Prepay/Postpay billing. | PAID / UNVERIFIED in AshenAI; exact-model consent is required because the API key inherits project billing status and AshenAI cannot inspect it. |
| Groq | Official docs state upgrading to Developer tier requires a valid payment method and Developer tier bills token usage; Free tier has separate limits. | PAID / UNVERIFIED in AshenAI; exact-model consent is required because the API key does not prove the account remains on Free tier. |
| SambaNova | Free Tier applies only when no payment method is linked; Developer Tier applies when a payment method is linked. Developer Tier has higher capacity; hosted models are Preview/evaluation only. | PAID / UNVERIFIED; exact-model consent is required because AshenAI cannot inspect the account tier from the API key. |
| Cerebras Inference | Current docs describe $5 in trial credits after adding a verified payment method. Credits expire 30 days after they are granted. There is no permanently renewing no-cost API tier; access stops when trial credits expire or run out until credits are purchased. | PAID / UNVERIFIED in AshenAI; exact-model consent is required. Do not describe Cerebras as a permanent free API provider. |
| Mistral API | Official docs state that Free mode includes no API usage. API requests made with Free-mode keys fail with HTTP 402 until prepaid credits/pay-as-you-go or a Pro/Team plan with API usage is enabled. | PAID / UNVERIFIED; exact-model consent is required. Never add Mistral API models to the Free allow-list based on free Vibe/Studio access. |
| OpenRouter | Explicit `:free` model variants have $0 inference pricing and provider/model request limits. Free-model daily caps depend on credits purchased; a negative account credit balance can still produce HTTP 402. | Personal Free-eligible routing uses `openrouter/free` and explicit `:free` variants only. A 402/429 fails safely; it never switches to a paid model. |

## Official sources

- [Cloudflare FLUX.1 Schnell model](https://developers.cloudflare.com/workers-ai/models/flux-1-schnell/)
- [Cloudflare Workers AI pricing](https://developers.cloudflare.com/workers-ai/platform/pricing/)
- [Z.AI GLM-Image generation API](https://docs.z.ai/api-reference/image/generate-image)
- [Z.AI pricing](https://docs.z.ai/guides/overview/pricing)
- [SambaNova rate-limit tiers](https://docs.sambanova.ai/docs/en/models/rate-limits)
- [OpenRouter free model limits](https://openrouter.ai/docs/api_reference/limits)
- [fal.ai FLUX Schnell pricing](https://fal.ai/models/fal-ai/flux/schnell)
- [fal.ai FLUX Schnell API](https://fal.ai/models/fal-ai/flux/schnell/api)
- [fal.ai Queue API](https://fal.ai/docs/documentation/model-apis/inference/queue)
- [Deepgram Flux TTS voices](https://developers.deepgram.com/docs/flux-tts/voices)
- [Deepgram Flux TTS batch API](https://developers.deepgram.com/docs/flux-tts/batch)
- [Deepgram speed and voice controls](https://developers.deepgram.com/docs/tts-voice-controls)
- [Deepgram pricing](https://deepgram.com/pricing)
- [Gemini API billing](https://ai.google.dev/gemini-api/docs/billing)
- [Groq rate limits](https://console.groq.com/docs/rate-limits)
- [Groq billing FAQs](https://console.groq.com/docs/billing-faqs)
- [Cerebras rate limits and Free Trial](https://inference-docs.cerebras.ai/support/rate-limits)
- [Mistral API usage and rate limits](https://docs.mistral.ai/admin/billing-usage/usage-limits/)
- [OpenRouter rate limits and key metadata](https://openrouter.ai/docs/api_reference/limits)
- [OpenRouter Free Models collection](https://openrouter.ai/collections/free-models)

## Engineering consequences

1. Keep Cerebras and Mistral out of AshenAI's Free-model allow-list.
2. Keep Gemini/Groq/OpenRouter free model policy explicit and warn that account-level billing and quotas are not observable by AshenAI.
3. Keep Cloudflare Workers AI chat out of the Free allow-list: AshenAI cannot determine the account plan from an API key, and Workers Paid bills usage beyond the daily free allocation. Keep the separate Cloudflare image adapter available with explicit account-billing caveats.
4. Zhipu currently documents CogView-3-Flash as a free image model. Recheck the current official catalog and account quotas before making a permanent no-cost guarantee.
5. Keep Deepgram Flux Cliff as the single Great Sage voice. Free starting credits are a provider promotion, not a permanent free TTS tier.
6. Treat provider discovery as metadata only. A new discovered model requires current billing evidence, adapter validation and explicit allow-list review before routing.

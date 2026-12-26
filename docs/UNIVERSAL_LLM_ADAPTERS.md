# Universal LLM Adapter Registry

AshenAI uses a lightweight, in-process Python gateway. The adapter registry is
the single source of truth for native chat transport compatibility. It adds
no sidecar, service, package dependency, shared credential pool, or
provider-controlled arbitrary URL.

## Registered native adapters

The registry describes the 21 chat providers already implemented by the
gateway:

- OpenAI-compatible Chat Completions: OpenAI, Groq, DeepSeek, OpenRouter,
  Mistral, Together AI, Cerebras, Google Gemini, Cohere, xAI, Fireworks AI,
  DeepInfra, SambaNova, NVIDIA NIM, Hugging Face, Chutes, SiliconFlow, Z AI,
  and LLM7.
- Native Anthropic Messages API.
- Cloudflare Workers AI's account-scoped OpenAI-compatible chat endpoint.

The registry drives gateway target construction and dashboard provider
diagnostics/discovery metadata. Existing provider IDs, stored credentials,
model selection and free-mode allow-list remain compatible.

## Capability truth model

The registry only claims transport features AshenAI actually implements:
text chat and streaming chat. Tool calling, vision, JSON-schema output,
context limits, structured output, and other model-specific features remain
not tested until model-level evidence or a real capability probe establishes
them. A successful dashboard or Discord setup request verifies text generation
and streaming for that exact model only; it does not verify tool calling,
vision, JSON-schema output, or the context limit. Protocol compatibility is
not proof that every model supports every feature.

Live model discovery is deliberately allow-listed rather than inferred from
OpenAI-compatible chat support. The current documented catalog set is OpenAI,
Groq, DeepSeek, OpenRouter, Mistral, Cerebras, Hugging Face, LLM7, Anthropic,
and Cohere. DeepSeek uses the root `https://api.deepseek.com/models` catalog
URL, separate from its chat base URL. Cohere chat uses its OpenAI-compatible
`/compatibility/v1` base, while its official catalog uses `/v1/models`; the
request filters with `endpoint=chat&page_size=1000` so embedding and audio
models do not appear in the chat selector.

Other registered chat adapters remain available, but their live model-list
request is disabled until the provider-specific endpoint, authentication,
response envelope, and chat-only filtering behavior are verified against
official documentation. These providers use curated model metadata instead.
This is intentional: a working `/chat/completions` route does not prove that
`/models` exists at the same base URL or returns only chat models. Cloudflare's
account-scoped model-list endpoint is also intentionally not guessed.

Official catalog references:
- [OpenAI models](https://developers.openai.com/api/reference/resources/models/methods/list)
- [Groq models](https://console.groq.com/docs/api-reference)
- [DeepSeek models](https://api-docs.deepseek.com/api/list-models/)
- [OpenRouter models](https://openrouter.ai/docs/api_reference/models)
- [Mistral models](https://docs.mistral.ai/api/endpoint/models)
- [Cerebras models](https://inference-docs.cerebras.ai/api-reference/models/list-models)
- [Hugging Face OpenAI-compatible model listing](https://huggingface.co/docs/inference-providers/hub-api)
- [LLM7 model catalog](https://docs.llm7.io/api-reference/introduction)
- [Anthropic models](https://platform.claude.com/docs/en/api/models/list)
- [Cohere models](https://docs.cohere.com/reference/list-models)

## Billing and Free mode

The adapter registry is independent of billing. It does not classify a
provider as free, enroll models, or change core.models.FREE_MODELS. Free-mode
authorization continues to come exclusively from the explicit allow-list
and existing AI policy. A successful API-key test proves one inference
request worked; it does not prove a permanent free entitlement.

Provider-intelligence catalogs remain discovery-only. The scheduled updater
maps known providers to registered native adapter IDs, while billing
verification remains evidence-gated and manual. New community-listed
services stay non-connectable until a native adapter and regression tests
are added.

## Safe extension contract

To add a provider:
1. Add a fixed provider ID, protocol, documented HTTPS base URL, endpoint
   paths, and credential scheme to core/llm_adapters.py.
2. Implement a native parser/transport path for unsupported protocols.
3. Add model-list discovery only when the official endpoint and response
   envelope are known; otherwise use curated IDs.
4. Add billing evidence separately. Never copy community free labels into
   core.models.FREE_MODELS.
5. Test target construction, credential validation, redaction, discovery,
   streaming, error classification and billing safety.
6. Update provider setup metadata/assets and user-facing documentation.

No user-supplied base URL is accepted. This prevents provider configuration
from becoming an SSRF primitive or sending credentials to an arbitrary host.

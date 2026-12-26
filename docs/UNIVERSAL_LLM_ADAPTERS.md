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

Model listing is attempted only for registered adapters with a known model
list path. A provider may use a different base URL for its catalog than for
chat: Cohere chat uses its OpenAI-compatible `/compatibility/v1` base, while
its official model catalog uses `/v1/models`; dashboard discovery filters this catalog with `endpoint=chat` so embedding and transcription models do not appear in the chat selector. Unsupported endpoints fall back
to curated metadata. Cloudflare's account-scoped model-list endpoint is
intentionally not guessed.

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

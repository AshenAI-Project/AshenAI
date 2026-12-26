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


## Live model-discovery contract audit — 26 December 2026

Live discovery is enabled only when an official provider reference documents the
catalog endpoint and required authentication scheme. The registry does not infer
a model-list route merely because a chat API is OpenAI-compatible.

| Provider | Catalog contract | Status |
|---|---|---|
| OpenAI | `GET /v1/models` — https://developers.openai.com/api/reference/resources/models/methods/list | Catalog documented; no chat-only filter, so curated fallback |
| Groq | `GET /openai/v1/models` — https://console.groq.com/docs/api-reference (catalog includes Whisper transcription models) | Catalog documented; no chat-only filter, so curated fallback |
| DeepSeek | Chat and catalog share `https://api.deepseek.com`; `GET /models` — https://api-docs.deepseek.com/api/list-models/ and https://api-docs.deepseek.com/ | Verified |
| OpenRouter | `GET /api/v1/models?endpoints=/api/v1/chat/completions` — https://openrouter.ai/docs/api_reference/models | Verified; chat endpoint filter |
| Mistral | `GET /v1/models` — https://docs.mistral.ai/api/endpoint/models | Verified; retain only `capabilities.completion_chat=true` |
| Together AI | No official catalog path/auth contract verified in this audit | Curated fallback |
| Cerebras | `GET /v1/models` — https://inference-docs.cerebras.ai/api-reference/models/list-models | Verified |
| Google Gemini | Native `GET /v1beta/models`, `x-goog-api-key`; use `baseModelId` — https://ai.google.dev/api/models | Verified |
| Cohere | `GET /v1/models?endpoint=chat&page_size=1000` — https://docs.cohere.com/reference/list-models | Verified |
| xAI | Chat base `https://api.grok.com/v1`; `GET /language-models` lists chat and image-understanding models — https://docs.grok.com/developers/rest-api-reference/inference/models and https://docs.grok.com/developers/model-capabilities/legacy/chat-completions | Verified; Chat Completions is now a legacy/deprecated endpoint; assess Responses API migration separately |
| Fireworks AI | `GET /v1/accounts/fireworks/models`, Bearer auth, `pageSize` max 200 — https://docs.fireworks.ai/api-reference/list-models | Catalog documented; chat-only filter not verified, so curated fallback |
| DeepInfra | No official catalog path/auth contract verified in this audit | Curated fallback |
| SambaNova | `GET https://api.sambanovacloud.com/api/v1/models?pageSize=50`, Bearer auth; extract `models[].spec.name` — https://docs.sambanova.ai/docs/api-reference/list-models | Verified; only the first page is currently consumed |
| NVIDIA NIM | The documented `GET /v1/models` belongs to self-hosted NIM containers, not hosted `integrate.api.nvidia.com`; no hosted catalog contract verified — https://docs.nvidia.com/nim/large-language-models/reference/api-reference | Curated fallback |
| Hugging Face | `GET /v1/models` — https://huggingface.co/docs/inference-providers/hub-api | Verified |
| Chutes | `GET /v1/models` — https://chutes.ai/docs/getting-started/first-api-request/ | Verified |
| SiliconFlow | Official `GET /v1/models` catalog exists, but a documented chat-only filter was not verified — https://siliconflow.readme.io/reference/retrieve-a-list-of-models | Curated fallback until a safe chat-only filter is verified |
| Z.AI | No official catalog contract verified in this audit | Curated fallback |
| LLM7 | `GET /v1/models` — https://docs.llm7.io/api-reference/endpoint/models-list | Verified; retain only records whose `modalities.output` includes `text` |
| Anthropic | `GET /v1/models?limit=1000`, Bearer auth plus `anthropic-version: 2026-10-21` — https://platform.claude.com/docs/en/api/models/list | Verified |
| Cloudflare Workers AI | Account-scoped catalog route is intentionally not guessed | Curated fallback |

The curated fallback is intentional, not an adapter failure: users can still
select a curated model ID and test inference. Discovery results do not certify
availability, free billing, entitlement, or per-model capabilities. Gemini's
catalog is a separate native endpoint; Cohere's catalog is filtered to chat
models. Mistral, OpenRouter and LLM7 also apply provider-specific
chat/output filters. SiliconFlow stays on curated metadata because its
catalog's chat-only filtering contract is not verified. xAI's current docs
mark Chat Completions as legacy/deprecated; a Responses API migration is a
separate protocol task and is not silently substituted here. OpenAI, Groq, Fireworks and NVIDIA remain on curated
metadata because their catalog response does not currently provide a
verified chat-only filter in this adapter. Pagination beyond the first
requested page is not represented as exhaustive unless the provider response
confirms it.

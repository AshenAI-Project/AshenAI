# Universal Provider Platform — phased implementation

## Goal
Use one provider identity, capability, and request/result contract across AshenAI
AI Chat, Imagine image generation, and Great Sage Voice while preserving the
existing security boundaries and provider-specific transport behavior.

## Current baseline
- Chat: 21 direct-provider transport adapters plus an optional owner-configured AshenAI Gateway gateway adapter in `core/llm_adapters.py`.
- Imagine: four direct-provider dispatchers plus optional AshenAI Gateway image generation in `core/providers/image.py`.
- Great Sage: one Deepgram TTS adapter in `core/providers/voice.py`.
- Discovery catalogs can contain research-only entries; those must never become
  executable adapters automatically.
- Existing key encryption, connection tests, billing policy, URL/SSRF defenses,
  quotas, and Discord persona constraints must remain authoritative.

## Current service matrix

| Service | Executable adapters | Verified integration scope | Explicit gaps |
|---|---|---|---|
| Chat | 21 direct-provider adapters; optional owner-configured AshenAI Gateway | Text chat, streaming, normalized usage; AshenAI Gateway user virtual keys and model discovery; Anthropic native Messages transport; Gemini through Google's official OpenAI-compatible endpoint | Native-only Gemini features and broader protocol-specific regression matrix |
| Imagine | Fal, Cloudflare Workers AI, Zhipu, AI Horde; optional AshenAI Gateway | Image generation through native adapters; AshenAI Gateway exact-model generation test and base64-only response handling | Cross-provider image editing, parameter negotiation, provider polling, and broader model-level verification |
| Great Sage Voice | Deepgram Flux Cliff | Fixed-identity TTS with normalized audio MIME and attachment delivery | STT, realtime audio, alternate TTS engines, and alternate voice profiles |

Billing is independent of protocol compatibility. AshenAI Gateway is never part of the
verified Free allow-list and requires explicit Paid mode. Unknown model features
remain `not_tested`; a successful connection test does not certify billing,
image editing, vision, tools, or audio capabilities.

## Phases

### Phase 1 — Shared service contracts and executable registry
- Introduce service enum, normalized descriptors, service-scoped capability
  records, typed chat/image/voice requests and normalized results.
- Build the executable provider registry from existing native registries only.
- Keep discovery-only candidates excluded.
- Add tests for registry coverage, service separation, model metadata, branding,
  and unknown provider rejection.
- This phase creates a stable seam; existing gateway/media execution remains
  delegated to its established code paths.

### Phase 2 — Chat gateway migration
- Route provider setup tests and normal chat through the contract.
- Add normalized errors, streaming/result envelope, model metadata and usage.
- Preserve free allow-list, personal-key priority, global Discord-only routing,
  rate limits, concurrency, retries and key redaction.
- Keep Anthropic and Cloudflare native protocol paths.

### Phase 3 — Imagine image adapter normalization
- Add request/response contracts for prompt, model, dimensions/quality where
  provider supports them, binary output, remote URL results and content type.
- Normalize provider-specific JSON, polling, base64, and URL downloads.
- Preserve safe HTTPS validation, SSRF controls, payload limits, quota and
  ambiguous-failure no-retry policy.
- Mark editing and other advanced features only when implemented and verified.

### Phase 4 — Great Sage audio adapter normalization
- Add normalized TTS and later STT contracts, audio formats, voice metadata,
  language, rate and streaming flags.
- Preserve Great Sage's fixed identity/voice policy unless explicitly changed.
- Add more engines behind opt-in voice profiles and quality checks; do not
  silently switch character voices.
- Distinguish TTS support from STT/realtime support.

### Phase 5 — Model capabilities and provider discovery alignment
- Track capability evidence per model and endpoint, not just provider.
- States: supported, unsupported, not_tested, and verified_at/source.
- Refresh model lists only from documented provider endpoints.
- Discovery should display Native, Universal-compatible, Experimental,
  Discovery-only, or Unsupported accurately.
- Billing/free eligibility remains separate from adapter compatibility.

### Phase 6 — Shared provider branding and UI
- One registry for canonical provider IDs, names, official logo/icon asset,
  fallback icon, docs links, protocol, and service capabilities.
- Use the same registry in Discord setup/discovery, dashboard, Imagine, and
  Great Sage voice.
- Add accessible alt text, responsive cards, missing-logo fallback, and no emoji
  substitution for a verified brand mark.
- Include provider image logos where appropriate, not merely tiny icons.

### Phase 7 — BYOK setup, diagnostics, and resilience
- Test key before saving; masked credentials; rotate/delete; model refresh;
  custom compatible endpoint only through strict allow-listed or SSRF-safe
  validation.
- Show last connection test, sanitized error, latency, capability evidence,
  and billing verification status.
- Keep user's dashboard keys isolated from global Discord keys.

### Phase 8 — Test matrix and docs
- Contract unit tests, protocol mocks, media fixtures, security regression tests,
  provider smoke tests that require user-owned keys, and Discord/dashboard
  end-to-end acceptance checklist.
- Update API docs, setup guides, provider matrix, privacy/billing notes, release
  checklist and migration notes.
- Merge/deploy only after explicit approval and acceptance evidence.

## Compatibility rules
1. OpenAI-compatible does not imply every feature is supported.
2. Chat models do not automatically provide image generation or audio.
3. Provider discovery data is informational and never executable configuration.
4. Community free claims never grant Free-mode access.
5. No unknown endpoint may receive a user's API key without validation.
6. Never report successful billing, free eligibility, or feature support based
   solely on a successful text connection test.
7. Keep provider-specific native adapters when protocols or features differ.
## Implementation progress — 2026-12-21

This log records code that has landed on the feature branch; it does not mark an
entire phase complete merely because its first integration exists.

### Implemented in the current branch
- Shared service-scoped descriptors and typed Chat, Image, and Voice request/result
  contracts, built only from executable native registries.
- Chat provider setup tests, normal Discord chat, and the operator-owned final fallback now use the shared chat request/stream contracts. The existing gateway still owns route selection, Free/Paid policy, key failover, circuit breakers, and usage events.
- Chat completion usage tuples are normalized to input_tokens and output_tokens;
  a shared streaming contract now emits normalized delta and usage events while
  delegating retry, circuit-breaker, and billing policy to the existing gateway.
- Discord Imagine and Great Sage commands use the shared image and voice
  contracts.
- Media payload types are detected from binary signatures. Discord attachment
  extensions now follow the normalized MIME type rather than assuming every
  voice result is MP3.
- Audio MP4 detection is restricted to known audio brands so generic MP4 video
  payloads are not mislabeled as audio.
- Contract tests cover service isolation, provider branding, MIME detection,
  extension mapping, chat usage normalization, streaming event normalization,
  AshenAI Gateway endpoint/key validation, AshenAI Gateway base64-only Imagine delivery, and
  dashboard/Discord setup behavior.
- AshenAI Gateway Chat and Imagine are optional behind the operator's AshenAI Gateway_URL. Each
  user supplies an personal provider API key virtual key; Paid mode is mandatory. Dashboard Chat
  discovers models; Discord Chat accepts a manual model ID. Imagine accepts a
  manual exact model ID and verifies it with a real generation test. The
  gateway endpoint cannot be changed by a dashboard user.
- Dashboard service discovery displays provider brand assets; Imagine setup has
  an exact-model input for AshenAI Gateway, and disabled saved AshenAI Gateway credentials stay
  visible for removal. Discord /setup supports the same user-owned Imagine key.

### Still open
- Chat orchestration now crosses the shared contract, but protocol-specific transports and gateway policy remain in the existing gateway; a later extraction of those transports is still open.
- No generic user-supplied custom-host OpenAI-compatible endpoint is enabled. The AshenAI Gateway exception is owner-configured only and must not be generalized until DNS rebinding, private/reserved IP, redirect, port, TLS, and credential-forwarding protections are independently tested.
- Native Gemini and Anthropic request/response behavior remains in the existing
  gateway; a complete adapter-by-adapter normalization and protocol test suite
  is still required.
- Image editing, dimensions/quality negotiation, URL/base64 response
  normalization across additional providers, and provider-specific async
  polling are not complete.
- STT, realtime audio, and additional TTS engines are not implemented. Great
  Sage remains Deepgram Flux Cliff; no alternate voice is silently selected.
- Service discovery now attaches model-level capability evidence. Chat text/stream and registered image/TTS adapter support are identified; exact model availability, vision, tool calling, image editing and other untested features remain explicitly not_tested. Great Sage STT is marked unsupported in this build.
- The canonical dashboard and Discord setup now expose the AshenAI Gateway Chat/Imagine
  paths conditionally on operator configuration and user Paid mode. Disabled
  saved media credentials remain removable. Live authenticated browser
  workflows and real provider-key smoke tests remain unverified.
- No real provider-key smoke test, Discord live test, authenticated dashboard
  browser test, or Wispbyte deployment test is claimed.

### Validation policy
- GitHub Actions is the source of truth for repository CI in this workflow.
- Full validation passed on commit 44d2ed96db60a3accf16b808f5840d44b357c6f8:
  812 Python tests passed; TypeScript Worker tests/typecheck and dashboard JS
  syntax checks passed; Docker image build and CodeQL passed.
- A later regression test caught an undefined user-ID variable in the new
  AshenAI Gateway Paid-mode media selection guard. It was corrected in commit
  0f44b1edfd831568ff07df81cdf88f1f36503dea; rerun CI is pending.
- Provider smoke tests requiring real keys remain opt-in and must use the
  user's own credentials; never put real keys in fixtures or logs.
- A successful build is not evidence of provider availability, billing
  eligibility, or complete service support.
- Do not merge or deploy this branch without explicit owner approval.

### AshenAI Gateway integration research and security boundary
- Official AshenAI Gateway documentation describes an OpenAI-compatible inference surface
  and multimodal operations including image generation, image variation, speech
  synthesis, and audio transcription. Provider/model support still depends on
  the configured AshenAI Gateway provider and exact model.
- AshenAI Gateway virtual keys are accepted on inference endpoints; management APIs
  require a separate management credential. The self-service quota endpoint is
  a documented exception. A user's virtual key must never be treated as an
  administrator token.
- Chat and Imagine image generation now support an optional owner-configured
  AshenAI Gateway endpoint through AshenAI Gateway_URL; users supply their own personal provider API key virtual
  keys, and Paid mode is required. The endpoint is not user-editable, public HTTP
  is rejected, and image responses must be base64 (provider-returned URLs are
  never fetched). AshenAI Gateway image editing and Voice operations are not yet
  connected to Great Sage.
- Arbitrary user-supplied gateway URLs remain disabled. Before that is enabled,
  requests need DNS/IP pinning and rebinding defenses, strict HTTPS/port
  validation, private/reserved-address rejection, redirect denial, TLS
  verification, bounded response sizes/timeouts, and no credential forwarding
  to a changed origin. A hostname-only check is insufficient.
- Reference documentation: https://docs.getAshenAI Gateway.ai/providers/supported-providers/openai
  https://docs.getAshenAI Gateway.ai/quickstart/gateway/multimodal
  https://docs.getAshenAI Gateway.ai/features/governance/virtual-keys
  https://docs.getAshenAI Gateway.ai/api-reference/governance/get-virtual-key-quota

# Universal Provider Platform — phased implementation

## Goal

Use one provider identity, capability, and request/result contract across AshenAI
AI Chat, Imagine image generation, and Great Sage Voice while preserving the
existing security boundaries and provider-specific transport behavior.

The AshenAI AI Gateway is an in-process application component. It owns provider
selection, credential resolution, policy, quotas, retries, circuit breakers,
failover, and usage accounting. Provider adapters call provider APIs directly;
there is no separately hosted Bifrost dependency, gateway URL, or gateway
virtual-key layer.

## Current service matrix

| Service | Native executable adapters | Current scope | Explicit gaps |
|---|---|---|---|
| Chat | 21 direct-provider adapters | Text chat, streaming, normalized usage; provider-native transports where required | Native-only provider features and broader protocol-specific regression matrix |
| Imagine | Fal, Cloudflare Workers AI, Zhipu, AI Horde | Image generation through native adapters; normalized payload and MIME handling | Cross-provider image editing, parameter negotiation, async polling, broader model-level verification |
| Great Sage Voice | Deepgram Flux Cliff | Fixed-identity TTS with normalized audio MIME and attachment delivery | STT, realtime audio, alternate TTS engines, alternate voice profiles |

Discovery catalogs may contain research-only entries. They must never become
executable adapters automatically. A provider being OpenAI-compatible does not
mean every feature, model, or billing mode is supported.

## Architecture and policy invariants

- The native AshenAI AI Gateway remains in-process; do not add a second gateway
  service or proxy layer without a separately reviewed requirement.
- Provider adapters use direct provider APIs and the shared service contracts.
- Dashboard credentials are user-owned BYOK credentials, encrypted at rest and
  isolated per account. Global OpenRouter credentials are Discord-only and
  must never be used for dashboard inference.
- Personal provider credentials take priority over the global Discord route.
  Free/Paid eligibility is independent of protocol compatibility and must be
  enforced by the gateway policy.
- Preserve quotas, concurrency limits, retries, circuit breakers, failover,
  usage events, key redaction, URL/SSRF defenses, and ambiguous-failure
  no-retry behavior.
- Great Sage retains its fixed Deepgram Flux Cliff identity. Do not silently
  switch voice providers or character profiles.
- Discovery-only candidates and unverified model capabilities remain
  informational; they are not executable configuration.
- Never log or commit real credentials. Provider smoke tests requiring keys
  must be opt-in and use user-owned credentials.

## Phases

### Phase 1 — Shared service contracts and executable registry
- Introduce service enum, normalized descriptors, service-scoped capability
  records, typed chat/image/voice requests, and normalized results.
- Build the executable provider registry from existing native registries only.
- Keep discovery-only candidates excluded.
- Test registry coverage, service separation, model metadata, branding, and
  unknown-provider rejection.

### Phase 2 — Chat contract integration
- Route provider setup tests and normal chat through the shared contract.
- Normalize errors, streaming/result envelopes, model metadata, and usage.
- Preserve Free/Paid policy, personal-key priority, global Discord-only routing,
  rate limits, concurrency, retries, and key redaction.
- Keep provider-native transports where protocol behavior differs.

### Phase 3 — Imagine image adapter normalization
- Normalize prompt, model, supported dimensions/quality, binary output,
  remote-URL results, and content type.
- Normalize provider-specific JSON, polling, base64, and URL downloads.
- Preserve safe HTTPS validation, SSRF controls, payload limits, quotas, and
  ambiguous-failure no-retry policy.
- Mark editing and advanced features only when implemented and verified.

### Phase 4 — Great Sage audio adapter normalization
- Add normalized TTS and later STT contracts, audio formats, voice metadata,
  language, rate, and streaming flags.
- Preserve Great Sage's fixed identity/voice policy unless explicitly changed.
- Add engines only behind opt-in voice profiles and quality checks.
- Distinguish TTS support from STT/realtime support.

### Phase 5 — Model capabilities and provider discovery alignment
- Track capability evidence per model and endpoint, not just provider.
- Use supported, unsupported, and not_tested states with verification date/source.
- Refresh model lists only from documented provider endpoints.
- Display Native, Universal-compatible, Experimental, Discovery-only, or
  Unsupported accurately.
- Keep billing/free eligibility separate from adapter compatibility.

### Phase 6 — Shared provider branding and UI
- Maintain one registry for canonical provider IDs, names, official logo/icon,
  fallback icon, documentation links, protocol, and service capabilities.
- Reuse it in Discord setup/discovery, dashboard, Imagine, and Great Sage.
- Provide accessible alt text, responsive cards, missing-logo fallback, and
  verified brand marks rather than emoji substitutions.
- Include provider image logos where appropriate, not merely tiny icons.

### Phase 7 — BYOK setup, diagnostics, and resilience
- Test keys before saving; support masked credentials, rotation/deletion, and
  model refresh.
- Permit custom compatible endpoints only after strict SSRF-safe validation.
- Show last connection test, sanitized error, latency, capability evidence,
  and billing verification status.
- Keep dashboard user keys isolated from global Discord keys.

### Phase 8 — Test matrix and documentation
- Maintain contract tests, protocol mocks, media fixtures, security regression
  tests, opt-in provider smoke tests, and Discord/dashboard acceptance checks.
- Update API docs, setup guides, provider matrix, privacy/billing notes, release
  checklist, and migration notes.
- Merge or deploy only after explicit owner approval and acceptance evidence.

## Compatibility rules

1. OpenAI-compatible does not imply every feature is supported.
2. Chat models do not automatically provide image generation or audio.
3. Provider discovery data is informational and never executable configuration.
4. Community free claims never grant Free-mode access.
5. No unknown endpoint may receive a user's API key without validation.
6. A successful connection test does not certify billing, free eligibility,
   image editing, vision, tools, or audio capabilities.
7. Keep provider-specific native adapters when protocols or features differ.

## Implementation progress — 2026-12-21

This log records work on the feature branch; it does not mark an entire phase
complete merely because its first integration exists.

### Implemented
- Shared service-scoped descriptors and typed Chat, Image, and Voice
  request/result contracts, built only from executable native registries.
- Chat provider setup tests, normal Discord chat, and the operator-owned final
  fallback use the shared chat request/stream contracts. The native gateway
  retains route selection, Free/Paid policy, key failover, circuit breakers,
  and usage events.
- Chat completion usage tuples normalize to input_tokens and output_tokens;
  streaming emits normalized delta and usage events.
- Discord Imagine and Great Sage commands use the shared image and voice
  contracts.
- Media payload types are detected from binary signatures. Discord attachment
  extensions follow normalized MIME type rather than assuming every voice
  result is MP3.
- Audio MP4 detection is restricted to known audio brands so generic MP4 video
  payloads are not mislabeled as audio.
- Contract tests cover service isolation, provider branding, MIME detection,
  extension mapping, chat usage normalization, streaming normalization, and
  dashboard/Discord setup behavior.
- Provider discovery attaches model-level capability evidence. Chat text/stream
  and registered image/TTS adapter support are identified; exact model
  availability, vision, tool calling, image editing, and other untested
  features remain explicitly not_tested. Great Sage STT is unsupported in this
  build.
- Dashboard service discovery displays provider brand assets and keeps
  dashboard BYOK separate from global Discord credentials.

### Still open
- Chat orchestration crosses the shared contract, but protocol-specific
  transports and gateway policy remain in the existing gateway; further
  extraction of transports is open.
- No generic user-supplied custom-host OpenAI-compatible endpoint is enabled.
  Before enabling one, DNS/IP pinning and rebinding defenses, strict HTTPS/port
  validation, private/reserved-address rejection, redirect denial, TLS
  verification, bounded response sizes/timeouts, and credential-origin
  protections need independent tests.
- Native Gemini and Anthropic request/response behavior remains in the existing
  gateway; a complete adapter-by-adapter normalization and protocol test suite
  is still required.
- Image editing, dimensions/quality negotiation, URL/base64 response
  normalization across additional providers, and provider-specific async
  polling are not complete.
- STT, realtime audio, and additional TTS engines are not implemented. Great
  Sage remains Deepgram Flux Cliff; no alternate voice is silently selected.
- Live authenticated browser workflows, real provider-key smoke tests, live
  Discord tests, and Wispbyte deployment tests remain unverified.

### Validation policy
- GitHub Actions is the source of truth for repository CI.
- The latest cleanup branch commit has passing Python unit tests, TypeScript
  Worker tests/typecheck, dashboard JavaScript syntax checks, Docker image
  build, and CodeQL. Vercel's status may fail independently because of its
  account build-rate limit; that is not a source compilation result.
- Provider smoke tests requiring real keys remain opt-in and must use
  user-owned credentials; never put real keys in fixtures or logs.
- A successful build is not evidence of provider availability, billing
  eligibility, or complete service support.
- Do not merge or deploy this branch without explicit owner approval.

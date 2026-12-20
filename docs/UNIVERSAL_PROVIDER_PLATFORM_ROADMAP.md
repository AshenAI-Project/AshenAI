# Universal Provider Platform — phased implementation

## Goal
Use one provider identity, capability, and request/result contract across AshenAI
AI Chat, Imagine image generation, and Great Sage Voice while preserving the
existing security boundaries and provider-specific transport behavior.

## Current baseline
- Chat: 21 registered transport adapters in `core/llm_adapters.py`.
- Imagine: four native provider dispatchers in `core/providers/image.py`.
- Great Sage: one Deepgram TTS adapter in `core/providers/voice.py`.
- Discovery catalogs can contain research-only entries; those must never become
  executable adapters automatically.
- Existing key encryption, connection tests, billing policy, URL/SSRF defenses,
  quotas, and Discord persona constraints must remain authoritative.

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

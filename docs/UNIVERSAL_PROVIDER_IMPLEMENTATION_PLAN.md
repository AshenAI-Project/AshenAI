# AshenAI Universal Provider Platform — End-to-End Implementation Plan

Status: active implementation plan for PR #80. This document distinguishes executable adapter support from discovery metadata and avoids claiming untested capabilities.

## Goals
One provider/model catalog and service-aware adapter layer shared by Discord and dashboard for Chat, Imagine (image), and Great Sage Voice (TTS/STT). Preserve existing gateway, encrypted BYOK storage, quotas, retries, media safety/SSRF controls, and the current Great Sage voice identity unless product policy is explicitly changed.

## Phases and acceptance criteria

### Phase 1 — Contract and registry
- Typed provider/service descriptors and request/result contracts for chat, image, TTS, and STT.
- Registry lists only adapters that can actually execute; research/discovery-only providers remain clearly non-routable.
- Capability states use supported / unsupported / experimental / not-tested, never optimistic defaults.
- Tests cover service isolation, unknown provider rejection, metadata/logo preservation, and adapter selection.

### Phase 2 — Chat protocol coverage
- Keep OpenAI-compatible Chat Completions as generic baseline; support configurable, validated base URLs for user-owned compatible endpoints.
- Native protocol implementations for Anthropic Messages and Gemini native API where required.
- Normalize streaming, non-streaming, usage, finish reason, errors, and optional tools/structured output without implying feature parity.
- Model listing and connection tests must be credential-safe, bounded, and report actionable errors.
- Tests use mocked HTTP for success, malformed payload, timeout, auth, rate limit, stream cancellation, and protocol-specific shapes.

### Phase 3 — Imagine / image generation
- Shared ImageRequest/ImageResult contract with prompt, optional negative prompt/size/format/model, and explicit supported edit/input-image features.
- Providers implement capabilities they truly expose; generic OpenAI-compatible image route only when endpoint semantics are verified/configured.
- Normalize binary/base64/URL results; validate outbound URLs, MIME, size, and download targets using existing SSRF defenses.
- Preserve quotas, ownership, credential resolution, and attachment delivery.
- Tests cover binary/base64/URL responses, unsupported editing, oversized content, unsafe URLs, timeouts, and provider errors.

### Phase 4 — Great Sage Voice / audio
- Shared TTSRequest/TTSResult and STTRequest/STTResult contracts; explicit audio formats, voices, language, streaming, and transcription capabilities.
- Keep Deepgram Great Sage fixed voice as current default; allow additional providers only through explicit setup/config and validated capability mapping.
- Normalize audio bytes/format and transcription text; bound payloads/timeouts and avoid leaking keys or user audio in logs.
- Tests cover synthesis, transcription, invalid format, missing capability, timeout, large payload, and Discord playback/delivery.

### Phase 5 — Model-level capability intelligence
- Separate provider protocol capabilities from model capabilities.
- Catalog fields include service, provider, model ID, modality, context/output limits when sourced, tool/vision/image/audio flags, availability, source, and checked-at timestamp.
- Unknown values stay unknown; provider refresh never grants executable adapter status.
- Cache with bounded TTL and resilient refresh; retain last-known-good snapshot.
- Tests cover stale catalog, bad upstream data, capability unknowns, and provider/model matching.

### Phase 6 — Unified branding and UX
- One provider identity/branding registry with verified logo asset/URL, display name, docs URL, protocol, adapter state, and service-specific availability.
- Same renderer/data contract for dashboard Chat, Imagine, Voice and Discord provider/model selection.
- Use official/local assets when available, safe fallback icon otherwise; accessible alt text and no emoji-only logos.
- Ensure provider cards never advertise unsupported service capabilities.

### Phase 7 — BYOK, endpoint validation, and security
- User-owned keys only for public dashboard BYOK; never silently route dashboard traffic through Discord global keys.
- Test-before-save, masked key display, rotate/delete, encrypted persistence, scoped ownership, and audit-safe error reporting.
- Validate custom endpoint URLs (HTTPS by default, allowlisted local exceptions only for self-hosted deployments), DNS/IP/private-network and redirect protections; prevent SSRF and credential forwarding to arbitrary hosts.
- Redact credentials, query strings, prompts/audio where sensitive; bound requests, responses, concurrency, and retries.
- Regression tests for SSRF, redirects, key exposure, cross-user access, and quota bypass.

### Phase 8 — Provider diagnostics and graceful failures
- Per provider/model/service status: configured, reachable, authenticated, compatible, capability-tested, and last-tested time.
- Normalize errors to safe actionable messages; distinguish unsupported, bad key, billing/quota, rate limit, timeout, provider outage, and malformed response.
- Never retry non-idempotent media generation blindly; document retry policy.

### Phase 9 — Test matrix and integration
- Unit and mocked protocol tests; contract tests for every adapter; Discord command tests; dashboard API tests; credential and permission tests.
- End-to-end acceptance: connect BYOK, test, save, refresh models, select model, Chat request, Imagine image delivery, Voice audio playback, revoke key, and verify access/persistence.
- CI runs lint/type checks, unit tests, security checks, Docker build/smoke, and no secret-bearing snapshots.
- External live-provider tests are opt-in, rate-limited, and use dedicated test credentials; do not claim live tests from mocks.

### Phase 10 — Documentation, release, and rollout
- Provider/adapter author guide, user setup guide, capability semantics, BYOK/security policy, troubleshooting, migration notes, changelog, and release checklist.
- Feature flags or staged rollout for new native adapters; preserve rollback path.
- Merge only after required CI is green and review confirms no production-key or billing-policy regressions. Deploy only with explicit release approval.

## Current known baseline (from main inspection)
- Chat registry in `core/llm_adapters.py` covers OpenAI-compatible chat providers plus Anthropic and Cloudflare-specific routing; model-level features are mostly `not_tested`.
- `core/providers/image.py` dispatches to four existing image backends (Fal, Cloudflare, Zhipu, AI Horde).
- `core/providers/voice.py` currently permits Deepgram only, preserving the fixed Great Sage voice.
- Provider discovery is broader than executable adapters; discovered candidates must not be treated as ready-to-use.
- Existing key encryption, quota, media safety, and SSRF protections are requirements to preserve.

## Work tracking
Do not mark a phase complete until implementation, focused tests, CI, and docs are checked. Record actual commit/CI results in PR #80; never describe a mocked test as a live provider test or an open PR as deployed.

# Service-aware provider discovery

AshenAI exposes three separate provider catalogs through the public
`/api/v1/provider-catalog` endpoint:

- **Chat** — imported from the community-maintained chat provider/model
  snapshot. A chat provider is marked connectable only when its adapter ID
  matches a native adapter shipped by AshenAI.
- **Image generation** — the native image adapters plus a small, curated
  research-candidate list. Research candidates are not discovered API
  integrations and cannot be connected.
- **Great Sage voice** — the Deepgram Flux Cliff native adapter plus a
  curated TTS research-candidate list. The active Great Sage voice remains
  locked to the configured Deepgram voice; candidates do not create a voice
  picker or change the character's identity.

## Status meanings

| Status | Meaning |
| --- | --- |
| `connectable` | AshenAI ships a native adapter and setup path for this service. |
| `discovery_only` | Informational candidate only; no native adapter is available. |
| `adapter_needed` | Integration work and exact-model tests are required before selection. |
| `unverified` | Billing, quota, account eligibility, or current availability has not been verified. |
| `usage_based` | Provider publishes usage-based pricing; the user's balance, plan and final charge still need review. |

## Safety rules

1. A chat model's presence does not imply image-generation or TTS support.
2. Community catalog claims never grant Free eligibility.
3. Discovery records never become routable automatically.
4. Candidate entries have no invented model IDs or endpoint URLs.
5. Provider endpoints are not taken from discovery metadata for outbound
   requests; adapters use reviewed, fixed endpoint definitions.
6. A successful connection test verifies one exact request only. It does not
   prove account billing, ongoing quota, or future availability.
7. Great Sage keeps one configured voice identity. New TTS candidates remain
   informational until a deliberate voice-quality and consistency review.
8. Media timeouts and ambiguous 5xx failures do not automatically rotate to a backup key, because the original generation may already have been accepted and billed.

## Current native media adapters

### Image generation

- fal.ai FLUX.1 Schnell (`fal-ai/flux/schnell`)
- Cloudflare Workers AI
- Z.AI (current GLM-Image model is paid; personal keys require exact provider consent)
- AI Horde

### Great Sage voice

- Deepgram Flux Cliff (`flux-cliff-en`)

## Research candidates

Image API candidates currently listed for evaluation: Replicate, Runware,
and Black Forest Labs.

TTS API candidates currently listed for evaluation: ElevenLabs, Cartesia,
OpenAI Realtime Audio, Google Cloud Text-to-Speech, and Azure AI Speech.

fal.ai FLUX Schnell is usage-based and is not Free-allowlisted. Its current model page lists $0.003 per megapixel, rounded up to the nearest megapixel; review the live page before each cost-sensitive rollout. The remaining candidates are documentation-backed research starting points, not claims of free access, current model availability, adapter compatibility, or production readiness. The list is maintained deliberately rather than
pretending there is a universal public image/TTS provider feed.

## Refresh and ownership

The chat snapshot is refreshed by the provider-intelligence workflow.
Image and voice candidate research is currently curated in
`core/providers/intelligence.py`; each candidate needs a reviewed adapter
and tests before it can be added to the connectable registry.

The provider-intelligence workflow refreshes the chat snapshot automatically. Discord `/setup` consumes the connectable/native integration registry and shows saved-connection indicators; it does not expose a manual provider search or a discovered-provider list. The Dashboard service discovery panel consumes the full service catalog for browsing and research. Dashboard media setup tests share the
per-user daily media allowance, enforce a short cooldown, and issue a
short-lived one-use ticket so a successful test can be reused when saving the
exact same provider, model and credential. User credentials remain in the
existing encrypted per-user storage and are never included in public catalog data.


## Fixed Great Sage TTS contract

AshenAI uses the single masculine Deepgram Flux TTS voice `flux-cliff-en` through the documented `/v2/speak` endpoint. The official voice catalog identifies Cliff as American English, male: [Deepgram Flux TTS voices](https://developers.deepgram.com/docs/flux-tts/voices). The request pins the `flux-cliff-en` identity, MP3 output, expressivity 0 and volume normalization. Default speed is 1.00x; `/voice` stores a per-user speed preference in the supported 0.5–1.5 range. Do not substitute an Aura voice or add an identity picker. Video generation remains out of scope.

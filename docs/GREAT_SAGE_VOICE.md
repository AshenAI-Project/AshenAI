# Great Sage Voice

## Product contract

- Great Sage is the default voice identity for every user: Deepgram Flux Cliff (flux-cliff-en).
- Users may personalize delivery speed without changing the voice identity or affecting another account.
- Default speed is **1.00x**. The private /settings voice menu supports 0.75x, 0.85x, 1.00x, 1.15x and 1.25x.
- /speak reads the saved per-user speed and sends it to the existing Deepgram Flux TTS adapter.
- The speed is validated again at the provider boundary (0.5x–1.5x); corrupt or unsupported saved values fall back to 1.00x.
- No voice identity picker, cross-provider voice failover, or video generation is added.

## Controls deliberately not exposed yet

Tone, accent, expressive delivery, language forcing, custom phoneme dictionaries and pause controls are not exposed as settings. The current adapter does not have a verified, tested mapping for those controls on this exact Flux batch voice. Do not display controls that are only cosmetic or silently ignore a user's selection. Revisit them only after provider documentation and real audio tests establish support.

## Privacy and quota

The preference is stored as a non-secret value in the existing meta table under a key scoped to the Discord user ID. It does not store speech text, audio, or provider credentials. Existing /speak credential isolation and shared-key daily quotas remain unchanged. Personal provider keys continue to use the user's provider quota.

## Acceptance

- Confirm /settings voice is private and rejects interactions from another user.
- Verify each speed option changes the Deepgram request's speed parameter.
- Verify reset and a fresh bot process return to 1.00x.
- Listen to real Discord output at the default and slower/faster settings before claiming voice-quality improvement.

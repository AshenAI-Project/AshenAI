# Provider credential lifecycle

## Personal AI provider keys

- User keys are encrypted at rest and scoped to the owning Discord user and provider.
- Up to five distinct credentials may be stored per provider. Disabled credentials still count toward this storage cap and duplicate detection; disabling a key is not deletion.
- The default credential list used by routing contains enabled keys. Internal capacity and duplicate checks include disabled entries so toggling a key off cannot bypass the cap or permit duplicate saves.
- A user's primary/backup priority applies only to enabled managed credentials. Legacy credentials remain compatibility fallbacks until removed or replaced.
- Removing a credential deletes its encrypted row. Removing a provider deletes that user's managed and legacy keys for the provider and clears the provider selection.
- A corrupted/unreadable personal credential fails closed; it must not silently fall back to an operator key or spend shared quota.

## Image and Great Sage voice credentials

- Manage image and voice connections from `/settings panel` → **Image Generation** or **Great Sage Voice**.
- If a provider connection already exists, changing its model or preferences reuses the saved credential. The UI should not ask for the same key again unless the user explicitly chooses **Replace key** or **Add backup key**.
- Connection removal is a separate, explicit action with confirmation. Removing a saved AshenAI credential prevents future AshenAI use; it does not revoke the key at the upstream provider.
- Great Sage remains pinned to Deepgram Flux Cliff (`flux-cliff-en`). Users may change supported delivery speed, but there is no voice identity picker and no cross-provider voice failover.
- Video generation is out of scope.
- Personal image/voice keys use the provider account's own quota and must not consume the shared operator quota. Shared media usage is subject to the per-user daily limits and aggregate operator safety ceilings documented in the end-to-end plan.

## Shared media credential ownership

- Shared image/voice credentials and shared provider/settings model selection are operator-controlled. Only the configured AshenAI owner may change or revoke them.
- Shared media requests must reserve quota atomically and refund reservations when generation fails before delivery. The quota day is UTC.
- User-facing setup/status must never render plaintext keys, ciphertext, or secret-bearing environment values.

## Operational and incident notes

- Credential revocation in AshenAI only prevents future use of the saved credential by AshenAI. If a key may be compromised, also revoke it in the provider's own console.
- User data export/deletion must include or delete associated credential metadata without exposing ciphertext or plaintext.
- Do not rotate or replace the production `MASTER_KEY` without an owner-approved, separately reviewed migration and recovery plan.

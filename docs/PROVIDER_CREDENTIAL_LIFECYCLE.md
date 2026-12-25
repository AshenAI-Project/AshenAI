# Provider credential lifecycle

## Personal provider keys

- User keys are encrypted at rest and scoped to the owning Discord user and provider.
- Up to five distinct credentials may be stored per provider. Disabled credentials still count toward this storage cap and are included in duplicate detection; disabling a key is not deletion.
- The default `credentials.list_keys()` view returns enabled keys for routing. Internal capacity and duplicate checks explicitly include disabled entries so toggling a key off cannot bypass the cap or permit duplicate saves.
- A user's primary/backup priority applies only to enabled managed credentials. Legacy credentials remain compatibility fallbacks until removed or replaced.
- Removing a credential deletes its encrypted row. Removing a provider deletes all of that user's managed and legacy keys for the provider and clears the provider selection.
- A corrupted/unreadable personal credential fails closed; it must not silently fall back to an operator key or spend shared quota.

## Media credentials

- `/mediareset` removes the invoking user's personal image/voice credential and personal provider/model selection.
- Only the configured AshenAI owner may use the OWNER choices to revoke shared media keys and shared provider/model selection.
- Great Sage voice remains fixed to Deepgram Flux Cliff; no voice picker exists. Video generation is out of scope.
- Key material is never rendered back to Discord or the dashboard after save. Reconnect a new key to rotate credentials.

## Operational notes

- Credential revocation prevents future AshenAI use of the saved key; it cannot revoke the key at the upstream provider. If a key may be compromised, also revoke it in that provider's console.
- User data export/deletion must include or delete associated credential metadata without exposing ciphertext or plaintext.

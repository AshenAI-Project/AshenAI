# Template Studio installation safety

AshenAI's Template Studio can create missing Discord roles, categories and channels and apply approved server settings. Installation is a privileged guild write and must remain explicit, scoped and recoverable.

## Authorization and request integrity

- Each server-management request revalidates the signed-in Discord user's current guild membership and Manage Server permission; do not rely only on a cached dashboard server list.
- Reject malformed guild IDs and guilds where the bot is not installed.
- Mutating guild endpoints require the session's matching CSRF token. Missing or mismatched tokens are rejected before a write.
- The bot must have the specific Discord channel/role permissions required for the requested structure. Do not create administrator-level roles or grant elevated permissions through a template.
- Rollback queries are scoped to the authorized guild and installation record.

## Preview and apply

- Preview is read-only: it checks the target guild and returns the exact proposed structure/settings and warnings without creating Discord resources or writing an installation snapshot.
- Applying requires a fresh preview for the same saved template and target guild, plus an explicit confirmation from the user. Unsaved template edits invalidate the preview.
- Preserve existing roles, categories and channels. Only create missing resources recorded by the installation snapshot.
- AI-generated suggestions use the signed-in user's personal provider credential, obey the current Free/Paid policy, and remain a draft until the user reviews and accepts them. Never save or apply a suggestion automatically.

## Partial installation and rollback

- Persist the installation snapshot after each created Discord resource so a later failure can be recovered.
- If snapshot persistence fails, attempt to delete the just-created resource. If that compensating deletion also fails, retain its ID in the in-memory recovery snapshot and make one final attempt to persist it.
- If the final snapshot write fails while a resource remains, return `manualCleanupRequired=true`, set `rollbackAvailable=false`, and list the affected resource IDs in the dashboard response. The UI must render these IDs as text, not HTML.
- Rollback restores the saved AI settings and deletes only role/category/channel IDs created by that installation. It must never delete pre-existing resources.
- A failed or incomplete rollback must be reported as incomplete; never claim success merely because a rollback request was accepted.

## Privacy and operational limits

- Template snapshots contain server structure and settings, not provider credentials or OAuth tokens.
- AI suggestion prompts and generated drafts are not automatically installed.
- Test the permission and role-hierarchy paths in an owner-controlled test guild before release. Offline tests do not prove live Discord permissions or OAuth behavior.
